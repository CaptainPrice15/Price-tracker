"""FastAPI backend + dashboard for the Price Tracker.

Run locally:
    uvicorn app:app --reload

On Vercel this module is imported by `api/index.py`.
"""
from __future__ import annotations

import io
import csv
import json
import logging
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from config import settings
from core import product_summary, run_all_checks
from database import get_db
from logging_config import configure_logging
from notifier import cooldown, send_alert
from products import (
    add_product,
    export_json,
    find_product,
    import_csv,
    import_json,
    load_products,
    remove_product,
    update_target,
)

configure_logging()
logger = logging.getLogger("price_tracker.api")

app = FastAPI(title="Price Tracker", version="2.0.0")
DASHBOARD_HTML = Path(__file__).resolve().parent / "templates" / "dashboard.html"


# --------------------------------------------------------------------------- #
# Request models
# --------------------------------------------------------------------------- #
class AddRequest(BaseModel):
    name: str
    url: str
    target_price: float


class RemoveRequest(BaseModel):
    query: str


class UpdateTargetRequest(BaseModel):
    query: str
    target_price: float


class TestNotificationRequest(BaseModel):
    channel: str | None = None


# --------------------------------------------------------------------------- #
# API endpoints
# --------------------------------------------------------------------------- #
@app.get("/health")
def health() -> JSONResponse:
    try:
        get_db().get_summary("__health__")
        db_ok = True
    except Exception as e:  # noqa: BLE001
        db_ok = False
        logger.error("DB health check failed: %s", e)
    return JSONResponse({"status": "ok", "database": "ok" if db_ok else "error"})


@app.get("/products")
def list_products() -> JSONResponse:
    products = load_products()
    return JSONResponse([product_summary(p) for p in products])


@app.get("/stats")
def stats() -> JSONResponse:
    products = load_products()
    summaries = [product_summary(p) for p in products]
    below_target = sum(1 for s in summaries if s["status"] == "target_met")
    with_errors = sum(1 for s in summaries if s["latest_error"])
    return JSONResponse(
        {
            "total": len(summaries),
            "below_target": below_target,
            "with_errors": with_errors,
            "channels": settings.channels,
        }
    )


@app.post("/add")
def add(req: AddRequest) -> JSONResponse:
    from scraper import PriceScraper

    scraper = PriceScraper()
    try:
        info = scraper.scrape(str(req.url))
        logger.info("Validated %s -> Rs. %s", req.name, info["price"])
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not validate URL or extract price: {e}")

    try:
        add_product(req.name, str(req.url), req.target_price)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return JSONResponse(
        {"status": "added", "name": req.name, "current_price": info["price"], "title": info.get("title")}
    )


@app.patch("/target")
def patch_target(req: UpdateTargetRequest) -> JSONResponse:
    try:
        product = update_target(req.query, req.target_price)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return JSONResponse({"status": "updated", "product": product})


@app.delete("/remove")
def remove(req: RemoveRequest) -> JSONResponse:
    if not remove_product(req.query):
        raise HTTPException(status_code=404, detail="Product not found")
    return JSONResponse({"status": "removed"})


@app.get("/history/{product_id:path}")
def history(product_id: str, limit: int = Query(100, le=500)) -> JSONResponse:
    records = get_db().get_price_history(product_id, limit)
    return JSONResponse(
        [
            {
                "price": r.price,
                "currency": r.currency,
                "scraped_at": r.scraped_at.isoformat(),
                "error": r.error_msg,
                "title": r.title,
                "image_url": r.image_url,
            }
            for r in records
        ]
    )


@app.get("/price-now/{product_id:path}")
def price_now(product_id: str) -> JSONResponse:
    product = find_product(product_id, load_products())
    if not product:
        raise HTTPException(status_code=404, detail="Unknown product id")
    from scraper import PriceScraper

    try:
        info = PriceScraper().scrape(product["url"])
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    return JSONResponse({"price": info["price"], "currency": "INR", "title": info.get("title")})


@app.post("/check")
def check(background_tasks: BackgroundTasks, wait: bool = Query(False)) -> JSONResponse:
    if wait:
        result = run_all_checks()
        return JSONResponse({"status": "done", **result})
    background_tasks.add_task(run_all_checks)
    return JSONResponse({"status": "scheduled", "message": "Price check started in background."})


@app.get("/api/check")
def api_check(background_tasks: BackgroundTasks) -> JSONResponse:
    """Vercel Cron entrypoint (used by vercel.json crons)."""
    background_tasks.add_task(run_all_checks)
    return JSONResponse({"status": "scheduled"})


@app.post("/test-notification")
def test_notification(req: TestNotificationRequest | None = None) -> JSONResponse:
    channel = req.channel if req else None
    results = send_alert(
        "Test Product",
        "https://example.com",
        19999.0,
        20000.0,
        alert_type="test",
    )
    if channel:
        results = {channel: results.get(channel, False)}
    return JSONResponse({"status": "sent", "results": results})


@app.post("/import")
async def import_products(
    format: str = Query("json", pattern="^(json|csv)$"),
    payload: str | None = None,
) -> JSONResponse:
    # Accept raw body for csv/json. For simplicity require a `?file=` style upload
    # is out of scope; we accept JSON body or CSV text via `payload`.
    if format == "json":
        if not payload:
            raise HTTPException(status_code=400, detail="JSON body required")
        import tempfile

        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        tmp.write(payload)
        tmp.close()
        added = import_json(tmp.name)
    else:
        if not payload:
            raise HTTPException(status_code=400, detail="CSV text required")
        import tempfile

        tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        tmp.write(payload)
        tmp.close()
        added = import_csv(tmp.name)
    return JSONResponse({"status": "imported", "added": added})


@app.get("/export")
def export(format: str = Query("json", pattern="^(json|csv)$")) -> StreamingResponse:
    products = load_products()
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["name", "url", "target_price"])
        for p in products:
            writer.writerow([p["name"], p["url"], p["target_price"]])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=products.csv"},
        )
    data = json.dumps(products, indent=2, ensure_ascii=False)
    return StreamingResponse(
        iter([data]),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=products.json"},
    )


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    if DASHBOARD_HTML.exists():
        return HTMLResponse(DASHBOARD_HTML.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Price Tracker</h1><p>Dashboard template not found.</p>")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
