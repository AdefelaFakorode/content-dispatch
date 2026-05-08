"""Buffer API integration.

Buffer's public API is in transition (classic v1 REST -> v2 GraphQL beta).
This module wraps the v1 ``updates/create`` endpoint, which still works with
classic access tokens. If/when migrating to v2, swap the body of
``post_content``; the rest of the agent doesn't need to change as long as
the ``PostResult`` contract is preserved.

API key is read from ``BUFFER_API_KEY`` in the environment (loaded from
``.env`` at startup by ``agent.py``).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from .logger import get_logger

logger = get_logger("poster")

BUFFER_API_BASE = "https://api.bufferapp.com/1"
UPDATES_ENDPOINT = f"{BUFFER_API_BASE}/updates/create.json"
REQUEST_TIMEOUT_SECONDS = 30

# Extensions Buffer treats as video vs photo; controls which form field we use.
_VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}


@dataclass
class PostResult:
    """Outcome of a single post attempt."""

    success: bool
    message: str
    response: dict[str, Any] | None = field(default=None)


def post_content(media_path: Path, config: dict[str, Any]) -> PostResult:
    """Send a media + caption to Buffer.

    Args:
        media_path: Local path to the image or video to upload.
        config:     Validated config dict (caption, profile_ids, scheduled_at, ...).

    Returns:
        PostResult with success/failure and any response body for logging.
    """
    api_key = os.getenv("BUFFER_API_KEY")
    if not api_key:
        return PostResult(False, "BUFFER_API_KEY missing from environment")

    payload: dict[str, Any] = {
        "text": config["caption"],
        # Buffer expects repeated profile_ids[] params; requests handles list values.
        "profile_ids[]": config["profile_ids"],
    }
    if config.get("scheduled_at"):
        payload["scheduled_at"] = config["scheduled_at"]
    else:
        # No schedule -> publish via Buffer's "now" flag.
        payload["now"] = "true"

    media_field = (
        "media[video]" if media_path.suffix.lower() in _VIDEO_EXTS else "media[photo]"
    )
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        with media_path.open("rb") as media_fh:
            files = {media_field: (media_path.name, media_fh)}
            response = requests.post(
                UPDATES_ENDPOINT,
                data=payload,
                files=files,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
    except requests.RequestException as exc:
        logger.exception("Network error posting to Buffer")
        return PostResult(False, f"network error: {exc}")

    if response.status_code >= 400:
        logger.error(
            "Buffer rejected post (status=%s): %s",
            response.status_code,
            response.text[:500],
        )
        return PostResult(
            False,
            f"Buffer returned {response.status_code}: {response.text[:200]}",
        )

    # Buffer normally returns JSON, but we degrade gracefully if it doesn't.
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text}

    return PostResult(True, "posted to Buffer", body)
