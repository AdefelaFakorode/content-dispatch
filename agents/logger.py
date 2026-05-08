"""Centralized logging for content-dispatch.

All modules call ``get_logger("modulename")`` to obtain a child logger under
the ``content-dispatch`` root. The root logger is configured exactly once,
attaching:

    * a rotating file handler  -> logs/activity.log
    * a stream handler         -> stdout (so we can tail in dev)

Rotation keeps the log file from growing unbounded during long-running
watcher sessions.
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# logs/ lives next to the repo root, one level above this `agents/` package.
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "activity.log"

ROOT_LOGGER_NAME = "content-dispatch"

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _configure_root() -> None:
    """Attach handlers to the root logger exactly once (idempotent)."""
    root = logging.getLogger(ROOT_LOGGER_NAME)
    if root.handlers:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,  # 5 MB per file
        backupCount=3,              # keep 3 rotated copies
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    root.setLevel(logging.INFO)
    root.addHandler(file_handler)
    root.addHandler(stream_handler)
    # Don't bubble up to Python's default root logger (avoids dup output).
    root.propagate = False


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a child logger under ``content-dispatch`` (or the root itself)."""
    _configure_root()
    if not name or name == ROOT_LOGGER_NAME:
        return logging.getLogger(ROOT_LOGGER_NAME)
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{name}")
