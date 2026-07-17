"""Vercel Python serverless entrypoint for the Price Tracker FastAPI app.

Vercel routes all requests to this module. The dashboard, API and cron
endpoint (`/api/check`) are served from the single ASGI app in `app.py`.
"""
import os
import sys

# Make the project root importable inside the Vercel build.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import app  # noqa: E402

# Vercel expects the ASGI/WSGI app to be named `app` in this module.
__all__ = ["app"]
