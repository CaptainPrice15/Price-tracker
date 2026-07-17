import csv
import json
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def _default_path() -> Path:
    return Path(__file__).resolve().parent / "products.json"


def _normalize(url: str) -> str:
    """Normalize a URL for stable comparison: lowercase scheme+host, drop fragment."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") if parts.path != "/" else parts.path
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def load_products(file: str | Path | None = None) -> list[dict]:
    path = Path(file) if file else _default_path()
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_products(products: list[dict], file: str | Path | None = None) -> None:
    path = Path(file) if file else _default_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(products, f, indent=2, ensure_ascii=False)


def find_product(query: str, products: list[dict]) -> dict | None:
    query_lower = query.lower()
    for product in products:
        if _normalize(query_lower) in _normalize(product["url"]) or query_lower in product["url"].lower():
            return product
        if query_lower in product["name"].lower():
            return product
    return None


def add_product(name: str, url: str, target_price: float) -> dict:
    products = load_products()
    norm = _normalize(url)
    if any(_normalize(p["url"]) == norm for p in products):
        raise ValueError(f"Product with URL {url} already exists.")
    new_product = {
        "name": name,
        "url": url,
        "target_price": float(target_price),
    }
    products.append(new_product)
    save_products(products)
    return new_product


def update_target(query: str, target_price: float) -> dict:
    products = load_products()
    product = find_product(query, products)
    if not product:
        raise ValueError("Product not found.")
    product["target_price"] = float(target_price)
    save_products(products)
    return product


def remove_product(query: str) -> bool:
    products = load_products()
    product = find_product(query, products)
    if not product:
        return False
    products.remove(product)
    save_products(products)
    return True


def export_json(file: str | Path | None = None) -> Path:
    path = Path(file) if file else (_default_path().with_suffix(".export.json"))
    data = load_products()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path


def import_json(path: str | Path) -> int:
    path = Path(path)
    with open(path, "r", encoding="utf-8") as f:
        incoming = json.load(f)
    if not isinstance(incoming, list):
        raise ValueError("JSON must contain a list of products.")
    products = load_products()
    seen = {_normalize(p["url"]) for p in products}
    added = 0
    for item in incoming:
        norm = _normalize(item["url"])
        if norm in seen:
            continue
        products.append(
            {
                "name": item["name"],
                "url": item["url"],
                "target_price": float(item["target_price"]),
            }
        )
        seen.add(norm)
        added += 1
    save_products(products)
    return added


def import_csv(path: str | Path) -> int:
    """CSV with columns: name,url,target_price (header optional)."""
    path = Path(path)
    added = 0
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)
    if not rows:
        return 0
    # Skip header if present.
    if rows[0] and rows[0][0].lower().strip() == "name":
        rows = rows[1:]
    products = load_products()
    seen = {_normalize(p["url"]) for p in products}
    for row in rows:
        if len(row) < 3 or not row[1].strip():
            continue
        norm = _normalize(row[1])
        if norm in seen:
            continue
        products.append(
            {
                "name": row[0].strip(),
                "url": row[1].strip(),
                "target_price": float(row[2]),
            }
        )
        seen.add(norm)
        added += 1
    save_products(products)
    return added
