import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import products as products_mod


def test_normalize_dedup(tmp_path, monkeypatch):
    monkeypatch.setattr(products_mod, "_default_path", lambda: tmp_path / "products.json")
    products_mod.save_products([], str(tmp_path / "products.json"))
    products_mod.add_product("A", "https://www.amazon.in/dp/ABC?ref=xyz", 100)
    # Identical normalized URL (same query) -> should be considered duplicate.
    import pytest

    with pytest.raises(ValueError):
        products_mod.add_product("B", "https://www.amazon.in/dp/ABC?ref=xyz", 200)


def test_update_target(tmp_path, monkeypatch):
    monkeypatch.setattr(products_mod, "_default_path", lambda: tmp_path / "products.json")
    products_mod.save_products([{"name": "A", "url": "https://www.amazon.in/dp/ABC", "target_price": 100}],
                               str(tmp_path / "products.json"))
    p = products_mod.update_target("amazon.in/dp/ABC", 150)
    assert p["target_price"] == 150


def test_import_export_csv(tmp_path, monkeypatch):
    monkeypatch.setattr(products_mod, "_default_path", lambda: tmp_path / "products.json")
    products_mod.save_products([], str(tmp_path / "products.json"))
    csv_path = tmp_path / "inp.csv"
    csv_path.write_text("name,url,target_price\nP1,https://www.amazon.in/dp/P1,100\nP2,https://www.amazon.in/dp/P2,200\n",
                        encoding="utf-8")
    added = products_mod.import_csv(csv_path)
    assert added == 2
    # Duplicate import should add nothing.
    assert products_mod.import_csv(csv_path) == 0
    out = products_mod.export_json(tmp_path / "out.json")
    assert out.exists()


def test_import_json(tmp_path, monkeypatch):
    monkeypatch.setattr(products_mod, "_default_path", lambda: tmp_path / "products.json")
    products_mod.save_products([], str(tmp_path / "products.json"))
    j = tmp_path / "inp.json"
    j.write_text('[{"name":"P1","url":"https://www.amazon.in/dp/P1","target_price":100}]', encoding="utf-8")
    assert products_mod.import_json(j) == 1
