# AGENTS.md

Compact guidance for OpenCode sessions in this repo.

## Commands
- Install deps (Windows): `.venv\Scripts\activate` then `pip install -r requirements.txt`. A `.venv` already exists here — use `.venv\Scripts\python.exe` / `.venv\Scripts\pytest`, not global Python.
- Run all tests: `pytest` (root has no pytest.ini/setup.cfg; uses defaults).
- Run one test: `pytest tests/test_api.py::test_health`.
- Start scheduler: `python tracker.py run` (also `once`, `list`, `add`, `remove`, `import-csv`).
- Start dashboard: `uvicorn app:app --reload` → http://localhost:8000.

## Verification gate
- **Tests are the only automated check.** There is NO CI, linter, formatter, or typechecker configured. Do not run `lint`/`typecheck`/format commands expecting them to work; `pytest` is the gate.
- Tests use saved HTML in `tests/fixtures/` and monkeypatch `scraper.PriceScraper`/`fetch` — they need **no network**. Do not add live-scraping tests; they will be slow/flaky in CI.

## Architecture (non-obvious)
- `core.py` is the single source of check logic (`check_product`, `run_all_checks`, `product_summary`). Both `app.py` (FastAPI) and `tracker.py` (CLI) import it. **Do not duplicate check logic** in either.
- `products.json` is the product source of truth. The DB (`database.py`) stores only **price history** — never the product list.
- `database.py` has two backends: SQLite (default, at `DATABASE_URL`) and Redis (enabled only if `REDIS_URL`/`KV_URL` is set). SQLite is **ephemeral on Vercel**; use Redis there.
- `templates/dashboard.html` is the entire frontend (vanilla JS + Chart.js via CDN). No build step. Frontend changes go in that one file.
- `api/index.py` is the Vercel serverless entrypoint; it just imports `app:app`. `vercel.json` uses the older `builds`/`routes` form + an hourly cron hitting `/api/check`.

## Config & env gotchas
- Precedence in `config.get`: **environment variable > `config.json` > default**. `config.json` does NOT override env.
- `.env` is loaded from repo root via `python-dotenv` and is gitignored. Copy `.env.example` to `.env`.
- Alert cooldown is persisted to `.alert_cooldown.json` (gitignored, repo root) and **survives restarts**. In tests, reset it with `notifier.cooldown.reset()` before asserting an alert fires.
- `CHANNELS` is a comma list: `email,telegram,desktop,webhook`. Webhook posts JSON to `WEBHOOK_URL`.

## Code conventions
- CLI output uses `Rs.` not the `₹` symbol — printing `₹` to the Windows console (cp1252) raises `UnicodeEncodeError`. Keep `Rs.` in any `print`/logging to stdout.
- Scraping is **parallel** (`ThreadPoolExecutor` in `run_all_checks`/`get_prices_concurrent`). `scraper.scrape()` returns a dict `{price,title,image,site}`; `get_price()` remains for backward compat.
- Adding a product (`/add`, `tracker.py add`) **validates by actually scraping the URL**, so it requires network access at add time.
