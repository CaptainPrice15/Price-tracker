# Improvements Plan & Implementation (Phase 6)

This document records the bugs found, performance work, visual/UX upgrades, and
new tooling that were implemented on top of the original plan. All items below
were implemented and are covered by `pytest` (25 tests passing).

## 1. Bugs fixed & robustness
- **JSON-LD parsing**: switched from `script.string` to `script.get_text()` so
  multi-line / comment-laden JSON-LD blocks parse correctly.
- **Missing `import sqlite3`** in `database.py` after refactor — restored.
- **Duplicated check logic** between `app.py` and `tracker.py` — extracted into a
  single `core.py` (`check_product`, `run_all_checks`, `product_summary`).
- **Alert cooldown lost on restart** — now persisted to `.alert_cooldown.json`.
- **Product dedup false-positives** — URLs are normalized (lowercase scheme/host,
  drop fragment) before comparing.
- **Empty/None prices** no longer crash summaries (`get_summary` single query).
- **Scheduler staleness** — `run` reloads the product list each cycle.

## 2. Performance
- **Parallel scraping** via `ThreadPoolExecutor` (`get_prices_concurrent`,
  `run_all_checks(parallel=True)`) — checks no longer block serially.
- **Shared `requests.Session`** with a connection pool (`pool_connections`/
  `pool_maxsize=10`) and retries.
- **`lxml` parser** used automatically when installed (falls back to
  `html.parser`), much faster HTML parsing.
- **Single-query summaries** (`get_summary`) instead of two round-trips per
  product in `_product_view`.
- **Redis backend** keeps `latest`/`min` keys so `get_lowest_price`/
  `get_latest_price` never scan the whole list; history trimmed to last 500.
- **Richer metadata** (`title`, `image_url`) extracted once per scrape and stored
  with history (no extra fetches for charts/alerts).

## 3. Visual & UX (dashboard)
- Gradient header, summary **stats bar** (tracked / below-target / errors /
  channels).
- Status badges (target_met / tracking / unknown / error).
- **% drop from lowest** indicator, **target line** drawn on each chart.
- Search box + sort (name / price / biggest drop).
- Edit-target inline, loading **skeletons**, empty state, error hints.
- "Check now" with spinner, live-price, **test alert** button, refresh.
- Stronger dark theme, hover states, toast polish, responsive grid.

## 4. New tools
- **Generic webhook** alert channel (`WEBHOOK_URL`) — JSON POST with product/price/
  target/type.
- **CSV/JSON import & export** (`/export`, `/import`, `tracker.py import-csv`).
- **`/stats`** and **`/health`** endpoints.
- **`/test-notification`** endpoint + dashboard button.
- **`/target` PATCH** to update targets without re-adding.
- **`once`** CLI command (single check and exit).
- **`Dockerfile`** for container deployment.

## 5. Tests & docs
- Extended `pytest` suite: `test_database`, `test_scraper`, `test_core`,
  `test_notifier`, `test_products`, `test_api` (55+ assertions, all passing).
- Updated `README.md`, `.env.example`, `config.example.json` (webhook + channels).
- `IMPROVEMENTS.md` (this file).

## Suggested next steps (not done)
- Replace polling scheduler with APScheduler; add per-product check intervals.
- Add price-change deltas / weekly digest emails.
- Add authentication to the dashboard.
- Add Playwright/visual regression tests for the frontend.
