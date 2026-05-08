"""content-dispatch entry point.

Loads ``.env``, ensures the drop/ directories exist, and starts the file
watcher. Runs until Ctrl-C.

Usage:
    python agent.py
"""
from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

from agents.logger import get_logger
from agents.watcher import start_watching

ROOT = Path(__file__).resolve().parent
PENDING_DIR = ROOT / "drop" / "pending"
PROCESSED_DIR = ROOT / "drop" / "processed"


def main() -> None:
    # Load .env before any module reads BUFFER_API_KEY.
    load_dotenv(ROOT / ".env")

    logger = get_logger()
    logger.info("Starting content-dispatch agent")

    start_watching(PENDING_DIR, PROCESSED_DIR)


if __name__ == "__main__":
    main()
