"""Shared timezone-aware browser samples."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from importlib.util import find_spec

import pytest

START = datetime(2026, 10, 25, tzinfo=timezone.utc)
DATA = {"Sensor": [(START + timedelta(hours=h), float(h + 1)) for h in (0, 1, 2, 8)]}

#: For tests that build a Plotly figure; CI also runs without the browser extra.
needs_plotly = pytest.mark.skipif(
    find_spec("plotly") is None, reason="needs the browser extra (plotly)"
)
