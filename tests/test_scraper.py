from bs4 import BeautifulSoup

from scraper import PriceScraper


def test_detect_site():
    assert PriceScraper.detect_site("https://www.amazon.in/dp/ABC123") == "amazon"
    assert PriceScraper.detect_site("https://www.flipkart.com/p/itm") == "flipkart"


def test_extract_product_id():
    assert PriceScraper.extract_product_id("https://www.amazon.in/dp/B0ABC12345", "amazon") == "B0ABC12345"
    assert PriceScraper.extract_product_id("https://www.flipkart.com/p/itm?pid=MOB123", "flipkart") == "MOB123"


def test_amazon_jsonld(amazon_html):
    soup = BeautifulSoup(amazon_html, "html.parser")
    assert PriceScraper._extract_amazon(soup) == 42999.0


def test_flipkart_jsonld(flipkart_html):
    soup = BeautifulSoup(flipkart_html, "html.parser")
    assert PriceScraper._extract_flipkart(soup) == 25999.0


def test_clean_price_handles_comma():
    assert PriceScraper._clean_price("₹42,999.00") == 42999.0
    assert PriceScraper._clean_price("1,250") == 1250.0


def test_scrape_returns_dict(amazon_html):
    scraper = PriceScraper()
    scraper.fetch = lambda url: amazon_html
    info = scraper.scrape("https://www.amazon.in/dp/ABC123")
    assert info["price"] == 42999.0
    assert info["site"] == "amazon"
    assert info["title"] is not None


def test_get_prices_concurrent():
    urls = ["https://www.amazon.in/dp/1", "https://www.flipkart.com/p/2"]

    class FakeScraper:
        def get_price(self, url):
            return 100.0 if "amazon" in url else 200.0

    import scraper as scraper_mod

    orig = scraper_mod.PriceScraper
    scraper_mod.PriceScraper = FakeScraper
    try:
        results = scraper_mod.get_prices_concurrent(urls)
    finally:
        scraper_mod.PriceScraper = orig
    assert results["https://www.amazon.in/dp/1"] == 100.0
    assert results["https://www.flipkart.com/p/2"] == 200.0

