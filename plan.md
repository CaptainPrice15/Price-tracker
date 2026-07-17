# Price Tracker — Improvement Plan

Turn the current basic scraper into a real, functional price-tracking application.

## Current State

A minimal Python script that:
- Scrapes Amazon/Flipkart prices (`scraper.py`)
- Checks against a target price and emails an alert (`notifier.py`, `tracker.py`)
- Runs an infinite hourly loop
- Reads products from `products.json`

Known gaps: secrets hardcoded in source, no price history, fragile selectors, no error
resilience/retries, no product management UI/CLI, no real notifications, no tests, no deployment.

---

## Phase 1 — Make it actually work reliably

1. **Move secrets to environment variables**
   - Extract Gmail sender/password from `notifier.py` into a `.env` file using `python-dotenv`.
   - Add `.env` to `.gitignore`.
2. **Persist price history**
   - Save every scraped price with a timestamp to `price_history.json` or SQLite.
   - Enables charts and "lowest price ever" tracking.
3. **Make scraping robust**
   - Use `requests.Session` with timeouts and retry/backoff.
   - Rotate User-Agents; handle bot-detection (Amazon blocks aggressively).
   - Fall back across multiple selectors per site.
   - Prefer JSON-LD / `meta` tags over single `select_one` calls.
4. **Graceful scheduler**
   - Replace `time.sleep` loop with `schedule` or `APScheduler`.
   - Add clean shutdown (Ctrl+C handler).

## Phase 2 — Product management

5. **CLI to manage products**
   - `python tracker.py add "Name" <url> <target>`, plus `list` / `remove`.
   - Stop hand-editing `products.json`.
6. **Validate URLs on add**
   - Confirm the product page loads and a price is found before saving.
   - Store detected site + stable product id.
7. **Clean up `products.json`**
   - Replace the fake Samsung URL with a real one; set realistic target prices.

## Phase 3 — Notifications & alerts

8. **Multiple channels**
   - Add Telegram bot and desktop notifications (`plyer`) alongside email.
9. **Smarter alerts**
   - Alert on "new lowest price" and "dropped below target".
   - Add a cooldown to avoid hourly spam.
10. **HTML email**
    - Include product image, current vs target price, and a direct link button.

## Phase 4 — Web UI (the "real app")

11. **FastAPI backend**
    - Endpoints: `/products`, `/add`, `/history/<id>`, `/price-now/<id>`.
12. **Dashboard frontend**
    - HTML/Chart.js or React showing:
      - Live price, target, status badge
      - Price history line chart per product
      - Lowest-ever price indicator
      - Add/remove product form
13. **Background worker**
    - Run the scraper as a service (FastAPI `BackgroundTasks` or separate worker) writing to the DB the UI reads.

## Phase 5 — Polish & deploy

14. **Config file**
    - `config.json` / `.env` for check interval, channels, thresholds.
15. **Logging**
    - Log to file instead of only `print`.
16. **Tests**
    - `pytest` with saved HTML fixtures so scrapers are testable without live sites.
17. **Deployment on Vercel**
    - Wrap the app as a Vercel Python function (FastAPI via `@vercel/python` or `asgi` entry).
    - Add `vercel.json` and ensure a WSGI/ASGI handler (`api/index.py` or `app.py`).
    - Use Vercel Cron or an external scheduler (e.g. GitHub Actions / EasyCron) to trigger price checks, since Vercel functions are serverless/ephemeral.
    - Store secrets in Vercel project environment variables (not `.env` in repo).
    - Use a persistent datastore (Vercel KV / Postgres / SQLite on mounted storage) for price history instead of local JSON.
18. **README**
    - Setup steps, env vars, screenshot.

---

## Suggested priority order

`1 → 3 → 2 → 4 → 5 → 8 → 11/12 → 16 → 17`

Start with Phase 1 (env secrets + price history + robust scraper) as the foundation.
