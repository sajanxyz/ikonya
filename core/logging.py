"""Logging configuration shared by all IKONYA subsystems."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from config import get_settings


def configure_logging() -> logging.Logger:
    """Configure structured, rotating application logs exactly once."""
    logger = logging.getLogger("ikonya")
    if logger.handlers:
        return logger

    settings = get_settings()
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    file_handler = RotatingFileHandler(
        settings.log_dir / "ikonya.log", encoding="utf-8", maxBytes=2_000_000, backupCount=5
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    logger.propagate = False
    return logger


logger = configure_logging()
