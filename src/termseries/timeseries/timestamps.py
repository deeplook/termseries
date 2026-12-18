"""Parse the timestamps found in data files and API responses."""

from __future__ import annotations

from datetime import datetime, timezone


def parse_timestamp(raw: str) -> datetime:
    """Parse an ISO 8601 string or Unix epoch into a UTC-aware datetime."""
    raw = raw.strip()

    # Try Unix epoch (pure numeric, possibly with decimal)
    try:
        ts = float(raw)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        # Platforms differ in how fromtimestamp rejects out-of-range epochs.
        pass

    # Handle trailing Z for Python 3.10 compat (fromisoformat doesn't accept it)
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"

    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt
