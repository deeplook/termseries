"""Shared timezone-aware browser samples."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

START = datetime(2026, 10, 25, tzinfo=timezone.utc)
DATA = {"Sensor": [(START + timedelta(hours=h), float(h + 1)) for h in (0, 1, 2, 8)]}
