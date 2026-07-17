import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
from fastapi.testclient import TestClient

import app as app_module
import database
import products as products_mod
from database import PriceHistoryDB, SQLiteBackend


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", str(tmp_path / "api.db"))
    import importlib

    importlib.reload(database)
    database._db_instance = None

    products_file = tmp_path / "products.json"
    monkeypatch.setattr(products_mod, "_default_path", lambda: products_file)
    products_mod.save_products([], str(products_file))

    monkeypatch.setattr(app_module, "get_db", lambda: database.get_db())
    return TestClient(app_module.app)


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_stats_empty(client):
    res = client.get("/stats")
    assert res.status_code == 200
    assert res.json()["total"] == 0


def test_products_and_history(client):
    products_mod.save_products([{"name": "Seed", "url": "https://www.amazon.in/dp/X1", "target_price": 1000}])
    db = database.get_db()
    db.save_price("https://www.amazon.in/dp/X1", "Seed", "amazon", 900.0, title="Seed", image_url="http://i")

    res = client.get("/products")
    assert res.status_code == 200
    body = res.json()
    assert body[0]["latest_price"] == 900.0
    assert body[0]["status"] == "target_met"
    assert body[0]["drop_pct"] is None

    hist = client.get("/history/" + "https://www.amazon.in/dp/X1")
    assert hist.status_code == 200
    assert hist.json()[0]["price"] == 900.0
    assert hist.json()[0]["title"] == "Seed"


def test_patch_target(client):
    products_mod.save_products([{"name": "Seed", "url": "https://www.amazon.in/dp/X1", "target_price": 1000}])
    res = client.patch("/target", json={"query": "amazon.in/dp/X1", "target_price": 800})
    assert res.status_code == 200
    assert res.json()["product"]["target_price"] == 800


def test_export_csv(client):
    products_mod.save_products([{"name": "Seed", "url": "https://www.amazon.in/dp/X1", "target_price": 1000}])
    res = client.get("/export?format=csv")
    assert res.status_code == 200
    assert "name,url,target_price" in res.text


def test_remove(client):
    products_mod.save_products([{"name": "Seed", "url": "https://www.amazon.in/dp/X1", "target_price": 1000}])
    res = client.request("DELETE", "/remove", json={"query": "amazon.in/dp/X1"})
    assert res.status_code == 200
    assert products_mod.load_products() == []


def test_check_wait(client, monkeypatch):
    products_mod.save_products([{"name": "Seed", "url": "https://www.amazon.in/dp/X1", "target_price": 1000}])
    # Patch run_all_checks to avoid network calls.
    monkeypatch.setattr(app_module, "run_all_checks", lambda: {"checked": 1, "errors": 0, "results": []})
    res = client.post("/check?wait=true")
    assert res.status_code == 200
    assert res.json()["checked"] == 1
