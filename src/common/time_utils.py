from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    """Return a stable ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def compact_utc_timestamp() -> str:
    """Return a UTC timestamp safe for identifiers and file paths."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
