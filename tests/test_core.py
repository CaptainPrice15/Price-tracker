import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import check_product, product_summary, run_all_checks
from database import PriceHistoryDB, SQLiteBackend
import products as products_mod


class FakeScraper:
    def __init__(self):
        self.calls = []

    def scrape(self, url):
        self.calls.append(url)
        if "fail" in url.lower():
            raise ValueError("boom")
        return {"price": 150.0, "title": "Fake", "image": "http://img", "site": "amazon"}


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", str(tmp_path / "core.db"))
    import importlib
    import database

    importlib.reload(database)
    database._db_instance = None
    monkeypatch.setattr(products_mod, "_default_path", lambda: tmp_path / "products.json")
    products_mod.save_products(
        [
            {"name": "Cheap", "url": "https://www.amazon.in/dp/CHEAP", "target_price": 200},
            {"name": "Fail", "url": "https://www.amazon.in/dp/FAIL", "target_price": 100},
        ],
        str(tmp_path / "products.json"),
    )
    return database.get_db()


def test_check_product(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    scraper = FakeScraper()
    res = check_product(scraper, {"name": "Cheap", "url": "https://www.amazon.in/dp/CHEAP", "target_price": 200})
    assert res["ok"] is True
    assert res["price"] == 150.0
    summary = product_summary({"name": "Cheap", "url": "https://www.amazon.in/dp/CHEAP", "target_price": 200})
    assert summary["latest_price"] == 150.0
    assert summary["status"] == "target_met"


def test_run_all_checks_parallel(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    import core as core_mod
    import scraper as scraper_mod

    orig_core = core_mod.PriceScraper
    orig_scraper = scraper_mod.PriceScraper
    core_mod.PriceScraper = FakeScraper
    scraper_mod.PriceScraper = FakeScraper
    try:
        result = run_all_checks()
    finally:
        core_mod.PriceScraper = orig_core
        scraper_mod.PriceScraper = orig_scraper
    assert result["checked"] == 2
    assert result["errors"] == 1
