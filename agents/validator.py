"""Validates JSON configs and media files before we hand anything to Buffer.

Returning a list of error strings (rather than raising) lets the caller log
*every* problem with a config in one pass, instead of fixing-then-rerunning
to discover the next issue.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Platforms supported by Buffer that we currently target.
ALLOWED_PLATFORMS: set[str] = {
    "instagram",
    "twitter",
    "tiktok",
    "youtube",
    "linkedin",
}

# File extensions Buffer commonly accepts. Extend as needed.
SUPPORTED_MEDIA_EXTS: set[str] = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
    ".mp4", ".mov", ".m4v", ".webm",
}


def validate_config(config: Any) -> list[str]:
    """Validate the parsed JSON config dict.

    Returns a list of human-readable error messages. An empty list means
    the config is valid.
    """
    errors: list[str] = []

    if not isinstance(config, dict):
        return ["config must be a JSON object at the top level"]

    # --- caption (required) ---
    caption = config.get("caption")
    if not isinstance(caption, str) or not caption.strip():
        errors.append("`caption` must be a non-empty string")

    # --- profile_ids (required, list of non-empty strings) ---
    profile_ids = config.get("profile_ids")
    if not isinstance(profile_ids, list) or not profile_ids:
        errors.append("`profile_ids` must be a non-empty list")
    elif not all(isinstance(p, str) and p.strip() for p in profile_ids):
        errors.append("`profile_ids` entries must be non-empty strings")

    # --- scheduled_at (optional, ISO 8601 with timezone, in the future) ---
    scheduled_at = config.get("scheduled_at")
    if scheduled_at is not None:
        if not isinstance(scheduled_at, str):
            errors.append("`scheduled_at` must be an ISO 8601 string or omitted")
        else:
            try:
                # Python's fromisoformat accepts "+00:00" but historically not "Z".
                dt = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
            except ValueError:
                errors.append(
                    f"`scheduled_at` is not valid ISO 8601: {scheduled_at!r}"
                )
            else:
                if dt.tzinfo is None:
                    errors.append("`scheduled_at` must include a timezone (e.g. ...Z)")
                elif dt < datetime.now(timezone.utc):
                    errors.append("`scheduled_at` is in the past")

    # --- platforms (required, list of allowed names) ---
    platforms = config.get("platforms")
    if not isinstance(platforms, list) or not platforms:
        errors.append("`platforms` must be a non-empty list")
    else:
        unknown = [p for p in platforms if p not in ALLOWED_PLATFORMS]
        if unknown:
            errors.append(
                f"unknown platform(s) {unknown}. "
                f"Allowed: {sorted(ALLOWED_PLATFORMS)}"
            )

    return errors


def validate_media_file(media_path: Path) -> list[str]:
    """Verify the media file exists, is non-empty, and has a known extension."""
    errors: list[str] = []

    if not media_path.exists():
        # Missing file is fatal — no point checking size/extension.
        return [f"media file not found: {media_path}"]

    if media_path.suffix.lower() not in SUPPORTED_MEDIA_EXTS:
        errors.append(
            f"unsupported media extension {media_path.suffix!r}. "
            f"Supported: {sorted(SUPPORTED_MEDIA_EXTS)}"
        )

    if media_path.stat().st_size == 0:
        errors.append(f"media file is empty: {media_path}")

    return errors
