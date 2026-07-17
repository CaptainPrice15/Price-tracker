import os
from pathlib import Path

from database import PriceHistoryDB, SQLiteBackend


def test_sqlite_history_roundtrip(tmp_path: Path):
    db = PriceHistoryDB(SQLiteBackend(tmp_path / "test.db"))
    pid = "https://example.com/p/1"
    db.save_price(pid, "Test", "flipkart", 100.0, title="Phone", image_url="http://x/y.jpg")
    db.save_price(pid, "Test", "flipkart", 90.0)
    db.save_price(pid, "Test", "flipkart", 95.0)

    summary = db.get_summary(pid)
    assert summary.latest_price == 95.0
    assert summary.lowest_price == 90.0

    history = db.get_price_history(pid)
    assert len(history) == 3
    # get_price_history returns DESC order; the titled record is the oldest.
    assert history[-1].title == "Phone"
    assert history[-1].image_url == "http://x/y.jpg"

    db.save_price(pid, "Test", None, None, error_msg="blocked")
    summary = db.get_summary(pid)
    assert summary.latest_price == 95.0
    assert summary.lowest_price == 90.0
    assert summary.latest_error == "blocked"


def test_get_db_default(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", str(tmp_path / "rt.db"))
    import importlib

    import database

    importlib.reload(database)
    db = database.get_db()
    db.save_price("x", "X", "amazon", 10.0)
    assert db.get_summary("x").latest_price == 10.0
