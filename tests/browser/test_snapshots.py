"""Tests for the live viewer snapshots."""

import time
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from termseries.browser.snapshots import ViewerSnapshots
from termseries.timeseries.cache import ObservationCache


def test_snapshot_eviction_preserves_latest_refresh():
    now = datetime.now(timezone.utc)
    fetch = Mock(side_effect=[{"A": [(now, float(i))]} for i in range(9)])
    snapshots = ViewerSnapshots(ObservationCache(fetch), "auto", None, "kW")
    tokens = [snapshots.load(["A"], refresh=True)[0] for _ in range(9)]
    with pytest.raises(ValueError, match="expired"):
        snapshots.load(["A"], snapshot=tokens[0])
    assert snapshots.load(["A"], snapshot=tokens[1])[1]["A"] == [(now, 1.0)]
    assert snapshots.load(["A"]) == (tokens[-1], {"A": [(now, 8.0)]}, {"A": "kW"})
    assert fetch.call_count == 9


def test_snapshot_rejects_mismatched_inputs_and_retains_last_good_refresh():
    now = datetime.now(timezone.utc)
    fetch = Mock(side_effect=[{"A": [(now, 1.0)]}, RuntimeError("offline")])
    snapshots = ViewerSnapshots(ObservationCache(fetch), "auto", None, None)
    original = snapshots.load(["A"])
    with pytest.raises(ValueError, match="expired"):
        snapshots.load(["B"], snapshot=original[0])
    with pytest.raises(RuntimeError, match="offline"):
        snapshots.load(["A"], refresh=True)
    assert snapshots.load(["A"]) == original
    assert snapshots.load(["A"], snapshot=original[0]) == original
    assert fetch.call_count == 2


def test_snapshot_keeps_the_time_its_data_was_fetched() -> None:
    def fetch(names: list[str], period: str) -> dict:
        return {name: [(datetime.now(timezone.utc), 1.0)] for name in names}

    snapshots = ViewerSnapshots(ObservationCache(fetch), "1d", None, None)
    first, _, _ = snapshots.load(["A"])
    fetched = snapshots.fetched_at[first]
    # Reusing cached data, alone or beside new data, must not look newer.
    assert snapshots.fetched_at[snapshots.load(["A"])[0]] == fetched
    both, _, _ = snapshots.load(["A", "B"])
    assert snapshots.fetched_at[both] == fetched
    # Windows clocks tick about every 16 ms, so wait past one tick.
    time.sleep(0.05)
    again, _, _ = snapshots.load(["A"], refresh=True)
    assert snapshots.fetched_at[again] > fetched
