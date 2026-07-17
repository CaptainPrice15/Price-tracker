"""Centralized logging configuration (stdout + optional rotating file)."""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import settings


def configure_logging() -> logging.Logger:
    logger = logging.getLogger()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    if not logger.handlers:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(fmt)
        logger.addHandler(stream)

        if settings.log_to_file_enabled and settings.log_file:
            log_path = Path(settings.log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(fmt)
            logger.addHandler(file_handler)

    return logging.getLogger("price_tracker")
