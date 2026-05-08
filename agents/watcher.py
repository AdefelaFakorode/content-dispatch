"""File system watcher.

Watches ``drop/pending/`` for new files. When a media file and a JSON config
sharing the same basename are both present, the pair is validated and posted
to Buffer; on success, both files are moved to ``drop/processed/``.

Design notes:
    * Either file in a pair may arrive first. We re-check on every event.
    * A small SETTLE_SECONDS pause lets large files finish copying before
      we open them.
    * An in-flight set + lock prevents double-processing when both files'
      events fire concurrently.
    * Exceptions in event handlers are caught and logged so one bad file
      never crashes the watcher loop.
"""
from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .logger import get_logger
from .poster import post_content
from .validator import (
    SUPPORTED_MEDIA_EXTS,
    validate_config,
    validate_media_file,
)

logger = get_logger("watcher")

# Grace period after a file event before we read the file. Large media files
# can take a moment to finish copying on Windows in particular.
SETTLE_SECONDS = 1.0


class DropHandler(FileSystemEventHandler):
    """Reacts to file events in ``drop/pending/``."""

    def __init__(self, pending_dir: Path, processed_dir: Path) -> None:
        self.pending_dir = pending_dir
        self.processed_dir = processed_dir
        self._in_flight: set[str] = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # watchdog callbacks
    # ------------------------------------------------------------------
    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        self._handle_change(Path(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        # Some tools save via rename — treat the destination as a new file.
        self._handle_change(Path(event.dest_path))

    # ------------------------------------------------------------------
    # public: startup catch-up
    # ------------------------------------------------------------------
    def scan_existing(self) -> None:
        """Process any pairs already sitting in pending/ at startup.

        Useful when files were dropped while the agent was offline.
        """
        seen: set[str] = set()
        for entry in self.pending_dir.iterdir():
            if entry.is_file() and entry.stem not in seen:
                seen.add(entry.stem)
                self._handle_change(entry)

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    def _handle_change(self, changed: Path) -> None:
        """Try to process the pair the changed file belongs to."""
        try:
            time.sleep(SETTLE_SECONDS)  # let any partner file land too

            stem = changed.stem
            media_path, config_path = self._locate_pair(stem)
            if media_path is None or config_path is None:
                logger.debug("Waiting for pair: %s", stem)
                return

            # Guard against duplicate processing when both events fire.
            with self._lock:
                if stem in self._in_flight:
                    return
                self._in_flight.add(stem)

            try:
                self._process_pair(media_path, config_path)
            finally:
                with self._lock:
                    self._in_flight.discard(stem)
        except Exception:
            # Last-resort guard: never let one bad file kill the watcher loop.
            logger.exception("Unhandled error processing %s", changed)

    def _locate_pair(self, stem: str) -> tuple[Path | None, Path | None]:
        """Find ``stem.json`` and a ``stem.<media-ext>`` in pending/."""
        config_candidate = self.pending_dir / f"{stem}.json"
        config_path = config_candidate if config_candidate.exists() else None

        media_path: Path | None = None
        for ext in SUPPORTED_MEDIA_EXTS:
            candidate = self.pending_dir / f"{stem}{ext}"
            if candidate.exists():
                media_path = candidate
                break

        return media_path, config_path

    def _process_pair(self, media_path: Path, config_path: Path) -> None:
        logger.info("Processing pair: %s + %s", media_path.name, config_path.name)

        # 1. Load + validate the JSON config.
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON in %s: %s", config_path.name, exc)
            return

        errors = validate_config(config) + validate_media_file(media_path)
        if errors:
            for err in errors:
                logger.error("Validation failed for %s: %s", config_path.name, err)
            return

        # 2. Post via Buffer.
        result = post_content(media_path, config)
        if not result.success:
            logger.error(
                "Post failed for %s: %s", media_path.name, result.message
            )
            return

        logger.info("Posted %s (%s)", media_path.name, result.message)

        # 3. Archive both files on success.
        self._archive(media_path, config_path)

    def _archive(self, *paths: Path) -> None:
        for p in paths:
            try:
                shutil.move(str(p), str(self.processed_dir / p.name))
            except OSError:
                logger.exception("Failed to move %s to processed/", p.name)


def start_watching(pending_dir: Path, processed_dir: Path) -> None:
    """Block forever, watching ``pending_dir`` for new media+config pairs."""
    pending_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    handler = DropHandler(pending_dir, processed_dir)

    # Pick up anything that landed while the agent was offline.
    handler.scan_existing()

    observer = Observer()
    observer.schedule(handler, str(pending_dir), recursive=False)
    observer.start()

    logger.info("Watching %s for new drops...", pending_dir)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutdown requested, stopping watcher.")
    finally:
        observer.stop()
        observer.join()
