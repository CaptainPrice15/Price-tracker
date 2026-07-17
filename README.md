# Price Tracker

A real, working price-tracking application for Amazon and Flipkart. It scrapes
product prices on a schedule, persists price history, alerts you when a price
drops below your target (or hits a new low), and exposes a FastAPI backend with
a Chart.js dashboard.

## Features

- Robust scraping with retries, rotating User-Agents, and multi-strategy price
  extraction (JSON-LD → meta tags → DOM selectors). Uses the fast `lxml` parser
  when available and **scrapes products in parallel** (ThreadPoolExecutor).
- Returns richer product info (price, title, image, site) used for nicer alerts
  and dashboard cards.
- Price history persisted in SQLite locally, or Redis/Upstash KV when deployed
  serverless (Vercel). New `get_summary` reads latest + lowest in a single query;
  Redis backend keeps `latest`/`min` keys so it never scans the full list.
- CLI to add / list / remove / import-csv products (add validates the URL by
  scraping it). `run` reloads the product list every cycle; `once` runs a single
  check and exits.
- Multi-channel alerts: email (HTML, with product image), Telegram, desktop, and
  a **generic webhook**. A disk-persisted cooldown avoids hourly spam and survives
  restarts.
- FastAPI dashboard (rewritten) with a summary stats bar, status badges, % drop
  from lowest, target line on each chart, search/filter/sort, edit-target, loading
  skeletons, empty state, and a "test alert" button.
- Graceful scheduler (`schedule`) with Ctrl+C / SIGTERM shutdown.
- `pytest` suite using saved HTML fixtures, plus core/notifier/products/api tests.
- Vercel-ready: ASGI entrypoint (`api/index.py`) + `vercel.json` with cron.
- Ships a `Dockerfile` for container deployment.

## Project layout

```
app.py              FastAPI app (API + dashboard)
api/index.py        Vercel serverless entrypoint
core.py             Shared check logic + parallel runner (used by app + tracker)
tracker.py          CLI + scheduler (run / once / list / add / remove / import-csv)
scraper.py          Robust parallel price scraper
notifier.py         Email / Telegram / desktop / webhook alerts
database.py         SQLite + Redis backends for price history
products.py         products.json management (+ CSV/JSON import-export)
config.py           Env + config.json loading
logging_config.py   stdout + rotating file logging
templates/dashboard.html  Frontend (Chart.js)
tests/              pytest fixtures + tests
Dockerfile          Container image
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
cp .env.example .env          # fill in your credentials
cp config.example.json config.json   # optional tweaks
```

### Environment variables

| Variable | Purpose |
| --- | --- |
| `EMAIL_SENDER` / `EMAIL_RECEIVER` / `EMAIL_APP_PASSWORD` | Gmail SMTP alerts |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Telegram alerts |
| `WEBHOOK_URL` | Generic JSON webhook alerts |
| `CHECK_INTERVAL_MINUTES` | Scheduler interval (default 60) |
| `COOLDOWN_HOURS` | Min hours between repeated alerts (default 6) |
| `CHANNELS` | Comma list: `email,telegram,desktop,webhook` |
| `DATABASE_URL` | SQLite path (local) |
| `REDIS_URL` / `KV_URL` | Enables Redis backend (Vercel KV / Upstash) |
| `LOG_LEVEL` / `LOG_FILE` | Logging config |

## Usage

```bash
# Start the scheduler (runs immediately, then every CHECK_INTERVAL_MINUTES)
python tracker.py run

# Manage products
python tracker.py list
python tracker.py add "iPhone 15" https://www.flipkart.com/... 60000
python tracker.py remove flipkart.com/...
python tracker.py import-csv products.csv   # columns: name,url,target_price
python tracker.py once                       # single check + exit

# Run the web dashboard
uvicorn app:app --reload
# open http://localhost:8000
```

### API endpoints

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | Dashboard |
| GET | `/health` | Health check (DB status) |
| GET | `/stats` | Aggregate stats (totals, below-target, errors, channels) |
| GET | `/products` | List products + latest/lowest price + status + drop % |
| POST | `/add` | Add a product (validates via scrape) |
| PATCH | `/target` | Update a product's target price |
| DELETE | `/remove` | Remove by name/URL substring |
| GET | `/history/{id}` | Price history (id = product URL) |
| GET | `/price-now/{id}` | Fetch current price now |
| POST | `/check` | Run all checks (`?wait=1` to run synchronously) |
| GET | `/api/check` | Cron endpoint (Vercel) |
| POST | `/test-notification` | Send a test alert to configured channels |
| GET | `/export?format=json\|csv` | Export tracked products |
| POST | `/import?format=json\|csv` | Import products (raw body) |

## Tests

```bash
pytest
```

Fixtures live in `tests/fixtures/`. Scrapers are tested against saved HTML so
no live site access is required.

## Deploy to Vercel

1. Push this repo to GitHub.
2. Import the project in Vercel.
3. Add the same environment variables (email/Telegram/Redis) in the Vercel
   project settings — do **not** commit `.env`.
4. For persistent price history, create a Vercel KV / Upstash Redis store and
   set `REDIS_URL` (or `KV_URL`). On Vercel, SQLite is ephemeral.
5. `vercel.json` defines an hourly cron that calls `/api/check`.

## Screenshot

![dashboard](docs/screenshot.png)

> Add a screenshot at `docs/screenshot.png` (the file is not committed by default).
