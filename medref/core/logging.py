"""File logging.

Everything diagnostic — LLM replies, MeSH decisions, queries and hit counts —
goes here rather than into the interface. The UI shows outcomes; the log holds
the reasoning, which is what you want when a search behaves oddly.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from medref.core.config import settings

_configured = False


def log_dir():
    return settings.data_dir / "logs"


def log_file():
    return log_dir() / "medref.log"


def configure_logging(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return

    log_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_file(), maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s  %(levelname)-7s %(name)-22s %(message)s")
    )

    root = logging.getLogger("medref")
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
    _configured = True
    root.info("=" * 60)
    root.info("MedRef started — logging to %s", log_file())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"medref.{name}")
