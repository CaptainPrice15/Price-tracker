"""Shared price-check logic used by both the scheduler (tracker.py) and the
FastAPI app. Supports parallel checking and a single source of truth for alerts."""
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from database import get_db, ProductSummary
from notifier import send_alert
from products import load_products
from scraper import PriceScraper

logger = logging.getLogger("price_tracker.core")


def check_product(scraper: PriceScraper, product: dict) -> dict:
    """Scrape one product, persist the result and fire alerts. Returns a summary dict."""
    name = product["name"]
    url = product["url"]
    target_price = float(product["target_price"])
    pid = url

    logger.info("Checking %s", name)
    try:
        info = scraper.scrape(url)
        price = info["price"]
        logger.info("%s: Rs. %s", name, price)
        db = get_db()
        db.save_price(
            product_id=pid,
            product_name=name,
            site=info["site"],
            price=price,
            title=info.get("title"),
            image_url=info.get("image"),
        )

        alerts = {}
        if price <= target_price:
            alerts = send_alert(
                name, url, price, target_price, image_url=info.get("image"), alert_type="target"
            )
        summary = db.get_summary(pid)
        if summary.lowest_price is not None and price <= summary.lowest_price:
            alerts = send_alert(
                name, url, price, target_price, image_url=info.get("image"), alert_type="lowest"
            )
        return {"name": name, "ok": True, "price": price, "alerts": alerts}
    except Exception as e:
        logger.error("Error for %s: %s", name, e)
        get_db().save_price(
            product_id=pid,
            product_name=name,
            site=None,
            price=None,
            error_msg=str(e),
        )
        return {"name": name, "ok": False, "error": str(e)}


def _safe_check(scraper: PriceScraper, product: dict) -> dict:
    try:
        return check_product(scraper, product)
    except Exception as e:  # noqa: BLE001
        return {"name": product.get("name"), "ok": False, "error": str(e)}


def run_all_checks(parallel: bool = True, max_workers: int = 4) -> dict:
    """Check every tracked product. Returns an aggregate result dict."""
    products = load_products()
    if not products:
        logger.warning("No products to check.")
        return {"checked": 0, "errors": 0, "results": []}

    scraper = PriceScraper()
    results: list[dict] = []
    if parallel:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = [ex.submit(_safe_check, scraper, p) for p in products]
            for future in as_completed(futures):
                results.append(future.result())
    else:
        for p in products:
            results.append(_safe_check(scraper, p))

    return {
        "checked": len(results),
        "errors": sum(1 for r in results if not r["ok"]),
        "results": results,
    }


def product_summary(product: dict) -> dict:
    """Build the dashboard / API view for a single product."""
    pid = product["url"]
    target = float(product["target_price"])
    summary: ProductSummary = get_db().get_summary(pid)
    latest = summary.latest_price
    lowest = summary.lowest_price

    if latest is None:
        status = "unknown"
    elif latest <= target:
        status = "target_met"
    else:
        status = "tracking"

    drop_pct = None
    if latest is not None and lowest is not None and lowest > 0 and latest < lowest:
        drop_pct = round((latest - lowest) / lowest * 100, 2)

    return {
        "id": pid,
        "name": product["name"],
        "url": product["url"],
        "target_price": target,
        "latest_price": latest,
        "lowest_price": lowest,
        "latest_scraped_at": summary.latest_scraped_at.isoformat() if summary.latest_scraped_at else None,
        "latest_error": summary.latest_error,
        "status": status,
        "drop_pct": drop_pct,
    }
