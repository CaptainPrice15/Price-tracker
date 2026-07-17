import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter, Retry

from config import settings

# Prefer the much faster lxml parser when available, fall back to stdlib.
try:
    BeautifulSoup("", "lxml")
    _PARSER = "lxml"
except Exception:  # pragma: no cover - depends on installed packages
    _PARSER = "html.parser"


def _user_agents() -> list[str]:
    return settings.user_agents or [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
    ]


def _build_session() -> requests.Session:
    session = requests.Session()
    retries = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10, max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class PriceScraper:
    """Robust price scraper with retries, UA rotation, concurrent fetches and
    multi-strategy extraction (JSON-LD -> meta -> DOM)."""

    def __init__(self, timeout: int = 20):
        self.timeout = timeout
        self.session = _build_session()
        self._agents = _user_agents()

    def _headers(self) -> dict:
        return {
            "User-Agent": random.choice(self._agents),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }

    def fetch(self, url: str) -> str:
        # Polite jittered delay to reduce bot-detection risk.
        time.sleep(random.uniform(0.5, 1.5))
        response = self.session.get(url, headers=self._headers(), timeout=self.timeout)
        response.raise_for_status()
        return response.text

    @staticmethod
    def detect_site(url: str) -> str:
        host = urlparse(url).netloc.lower()
        if "amazon" in host:
            return "amazon"
        if "flipkart" in host:
            return "flipkart"
        raise ValueError(f"Unsupported site: {url}")

    @staticmethod
    def extract_product_id(url: str, site: str) -> str | None:
        parsed = urlparse(url)
        if site == "amazon":
            match = re.search(r"(/dp/|/gp/product/)([A-Z0-9]{10})", parsed.path)
            if match:
                return match.group(2)
        elif site == "flipkart":
            match = re.search(r"\bpid=([A-Z0-9]+)\b", parsed.query)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _clean_price(text: str | None) -> float:
        if not text:
            raise ValueError("Empty price text")
        text = text.replace(",", "").replace("\u20b9", "").replace("$", "").replace("₹", "")
        match = re.search(r"\d+(?:\.\d{1,2})?", text)
        if not match:
            raise ValueError(f"Could not parse price from: {text!r}")
        return float(match.group())

    @staticmethod
    def _extract_jsonld_price(soup: BeautifulSoup) -> float | None:
        scripts = soup.find_all("script", type="application/ld+json")
        for script in scripts:
            raw = script.get_text()  # more robust than .string for multi-line blocks
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            candidates = data if isinstance(data, list) else [data]
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                offers = candidate.get("offers")
                if isinstance(offers, dict) and offers.get("price"):
                    try:
                        return float(offers["price"])
                    except (ValueError, TypeError):
                        pass
                elif isinstance(offers, list):
                    for offer in offers:
                        if isinstance(offer, dict) and offer.get("price"):
                            try:
                                return float(offer["price"])
                            except (ValueError, TypeError):
                                pass
        return None

    @staticmethod
    def _extract_meta_price(soup: BeautifulSoup) -> float | None:
        for selector in [
            "meta[property='og:price:amount']",
            "meta[property='product:price:amount']",
            "meta[name='price']",
            "meta[itemprop='price']",
        ]:
            tag = soup.select_one(selector)
            if tag and tag.get("content"):
                try:
                    return PriceScraper._clean_price(tag["content"])
                except ValueError:
                    continue
        return None

    @classmethod
    def _extract_amazon(cls, soup: BeautifulSoup) -> float:
        price = cls._extract_jsonld_price(soup)
        if price:
            return price
        price = cls._extract_meta_price(soup)
        if price:
            return price
        for selector in [
            ".a-price.a-text-price.a-size-medium.apexPriceToPay .a-offscreen",
            ".a-price.aok-align-center .a-offscreen",
            ".a-price-whole",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            ".a-price .a-offscreen",
            "span.a-price-whole",
            "span.a-offscreen",
        ]:
            tag = soup.select_one(selector)
            if tag and tag.get_text(strip=True):
                try:
                    return cls._clean_price(tag.get_text(strip=True))
                except ValueError:
                    continue
        raise ValueError("Amazon price not found. Page may be blocked or selectors changed.")

    @classmethod
    def _extract_flipkart(cls, soup: BeautifulSoup) -> float:
        price = cls._extract_jsonld_price(soup)
        if price:
            return price
        price = cls._extract_meta_price(soup)
        if price:
            return price
        for selector in [
            "div._30jeq3",
            "div._1_WHN1",
            "div._25b18c",
            "div.CEmiEU",
            "span.B_NuCI",
            "[class*='price']",
        ]:
            tag = soup.select_one(selector)
            if tag and tag.get_text(strip=True):
                try:
                    return cls._clean_price(tag.get_text(strip=True))
                except ValueError:
                    continue
        raise ValueError("Flipkart price not found. Page may be blocked or selectors changed.")

    @staticmethod
    def _extract_title(soup: BeautifulSoup) -> str | None:
        tag = soup.select_one("meta[property='og:title']")
        if tag and tag.get("content"):
            return tag["content"].strip()
        if soup.title and soup.title.string:
            return soup.title.string.strip()
        tag = soup.find("h1")
        if tag:
            return tag.get_text(strip=True)
        return None

    @staticmethod
    def _extract_image(soup: BeautifulSoup) -> str | None:
        tag = soup.select_one("meta[property='og:image']")
        if tag and tag.get("content"):
            return tag["content"].strip()
        tag = soup.select_one("img[itemprop='image']")
        if tag and tag.get("src"):
            return tag["src"].strip()
        tag = soup.select_one("meta[property='product:image']")
        if tag and tag.get("content"):
            return tag["content"].strip()
        return None

    def _extract_price(self, soup: BeautifulSoup, site: str) -> float:
        if site == "amazon":
            return self._extract_amazon(soup)
        if site == "flipkart":
            return self._extract_flipkart(soup)
        raise ValueError("Unsupported site")

    def scrape(self, url: str) -> dict:
        """Return a dict with price, title, image and detected site."""
        html = self.fetch(url)
        soup = BeautifulSoup(html, _PARSER)
        site = self.detect_site(url)
        price = self._extract_price(soup, site)
        return {
            "price": price,
            "title": self._extract_title(soup),
            "image": self._extract_image(soup),
            "site": site,
        }

    def get_price(self, url: str) -> float:
        return self.scrape(url)["price"]


def get_prices_concurrent(urls: list[str], max_workers: int = 4) -> dict[str, float | Exception]:
    """Fetch prices for many URLs in parallel using a shared session."""
    scraper = PriceScraper()
    results: dict[str, float | Exception] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(scraper.get_price, u): u for u in urls}
        for future in as_completed(futures):
            url = futures[future]
            try:
                results[url] = future.result()
            except Exception as e:  # noqa: BLE001 - we want the exception object
                results[url] = e
    return results


# Backwards-compatible convenience function.
def get_price(url: str) -> float:
    return PriceScraper().get_price(url)
