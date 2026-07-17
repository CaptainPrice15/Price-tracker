import argparse
import logging
import signal
import sys
import time

import schedule

from config import settings
from core import run_all_checks
from logging_config import configure_logging
from products import import_csv, load_products

logger = logging.getLogger("tracker")
configure_logging()

# Global flag for graceful shutdown
_running = True


def _handle_signal(signum, frame):
    global _running
    logger.info("Received signal %s, shutting down gracefully...", signum)
    _running = False


def _job():
    result = run_all_checks()
    logger.info("Check complete: %s checked, %s errors", result["checked"], result["errors"])


def run_scheduler():
    if not load_products():
        logger.warning("No products found. Add products with `python tracker.py add`.")
        return

    interval_minutes = max(1, settings.check_interval_minutes)
    logger.info("Scheduler started: checking every %s minute(s). Press Ctrl+C to stop.", interval_minutes)

    # Run immediately, then on schedule. Products are reloaded each cycle.
    _job()
    schedule.every(interval_minutes).minutes.do(_job)

    while _running:
        schedule.run_pending()
        time.sleep(1)


def cli_list():
    products = load_products()
    if not products:
        print("No products tracked.")
        return
    for idx, product in enumerate(products, 1):
        print(f"{idx}. {product['name']}")
        print(f"   URL: {product['url']}")
        print(f"   Target: Rs. {product['target_price']}")


def cli_add(name: str, url: str, target: str):
    from scraper import PriceScraper

    try:
        target_price = float(target)
    except ValueError:
        print("Invalid target price. Please enter a number.")
        sys.exit(1)

    print(f"Validating {url} ...")
    try:
        info = PriceScraper().scrape(url)
        print(f"Found current price: Rs. {info['price']}")
    except Exception as e:
        print(f"Could not validate URL or extract price: {e}")
        sys.exit(1)

    from products import add_product

    try:
        add_product(name, url, target_price)
        print(f"Added '{name}' with target Rs. {target_price}")
    except ValueError as e:
        print(e)
        sys.exit(1)


def cli_remove(query: str):
    from products import remove_product

    if remove_product(query):
        print("Product removed.")
    else:
        print("Product not found.")
        sys.exit(1)


def cli_import_csv(path: str):
    try:
        added = import_csv(path)
        print(f"Imported {added} new product(s) from {path}")
    except Exception as e:
        print(f"Import failed: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Price Tracker")
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    subparsers.add_parser("run", help="Start the hourly price-check scheduler")
    subparsers.add_parser("once", help="Run a single price check and exit")
    subparsers.add_parser("list", help="List tracked products")

    add_parser = subparsers.add_parser("add", help="Add a product to track")
    add_parser.add_argument("name", help="Product name")
    add_parser.add_argument("url", help="Product URL")
    add_parser.add_argument("target", help="Target price")

    remove_parser = subparsers.add_parser("remove", help="Remove a product by name or URL")
    remove_parser.add_argument("query", help="Product name or URL substring")

    import_parser = subparsers.add_parser("import-csv", help="Import products from a CSV file")
    import_parser.add_argument("path", help="Path to CSV (columns: name,url,target_price)")

    args = parser.parse_args()

    signal.signal(signal.SIGINT, _handle_signal)
    try:
        signal.signal(signal.SIGTERM, _handle_signal)
    except (ValueError, AttributeError):
        pass

    if args.command == "list":
        cli_list()
    elif args.command == "add":
        cli_add(args.name, args.url, args.target)
    elif args.command == "remove":
        cli_remove(args.query)
    elif args.command == "import-csv":
        cli_import_csv(args.path)
    elif args.command == "once":
        result = run_all_checks()
        print(f"Checked {result['checked']} products, {result['errors']} errors.")
    else:
        run_scheduler()


if __name__ == "__main__":
    main()
