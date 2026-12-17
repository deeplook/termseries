"""Observation reuse without incremental source fetching."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from termseries.browser.snapshots import ViewerSnapshots
from termseries.sources.yahoo import yahoo_auto_interval
from termseries.timeseries.cache import ObservationCache


def test_reorder_add_subset_and_refresh():
    now = datetime.now(timezone.utc)
    fetch = Mock(side_effect=lambda names, period: {n: [(now, 1.0)] for n in names})
    cache = ObservationCache(fetch)
    cache.load(["A", "B"], "1y")
    assert list(cache.load(["B", "A"], "1y")) == ["B", "A"]
    assert fetch.call_count == 1
    cache.load(["B", "A", "C"], "1y")
    fetch.assert_called_with(["C"], "1y")
    cache.load(["A"], "1y", refresh=True)
    fetch.assert_called_with(["A"], "1y")
    assert fetch.call_count == 3


def test_narrow_range_requires_matching_resolution():
    now = datetime.now(timezone.utc)
    points = [(now - timedelta(days=d), float(d)) for d in (200, 30, 0)]
    fetch = Mock(return_value={"A": points})
    cache = ObservationCache(fetch, yahoo_auto_interval)
    cache.load(["A"], "1y")
    result = cache.load(["A"], "3mo")
    assert result["A"] == points[1:]
    assert fetch.call_count == 1
    cache.load(["A"], "1d")
    assert fetch.call_count == 2
    cache.load(["A"], "max")
    assert fetch.call_count == 3


def test_failed_refresh_retains_cache_and_returned_data_is_not_mutable_cache():
    fetch = Mock(return_value={"A": [(datetime.now(timezone.utc), 1.0)]})
    cache = ObservationCache(fetch)
    result = cache.load(["A"], "1y")
    result["A"].clear()
    fetch.side_effect = RuntimeError("offline")
    with pytest.raises(RuntimeError):
        cache.load(["A"], "1y", refresh=True)
    assert len(cache.load(["A"], "1y")["A"]) == 1


def test_expanded_inputs_are_not_split_into_series():
    fetch = Mock(
        return_value={"sensor / temperature": [(datetime.now(timezone.utc), 1.0)]}
    )
    cache = ObservationCache(fetch)
    cache.load(["file.csv"], "1y")
    cache.load(["file.csv"], "1y")
    assert fetch.call_count == 1
    cache.load(["file.csv", "other.csv"], "1y")
    fetch.assert_called_with(["file.csv", "other.csv"], "1y")


def test_generic_raw_policy_reuses_expanded_source_window():
    now = datetime.now(timezone.utc)
    points = [(now - timedelta(days=d), float(d)) for d in (200, 30, 0)]
    fetch = Mock(return_value={"notes.weight": points})
    cache = ObservationCache(fetch, lambda period: "raw")
    cache.load(["notes/"], "1y")
    assert cache.load(["notes/"], "3mo")["notes.weight"] == points[1:]
    assert fetch.call_count == 1
    cache.load(["notes/"], "2y")
    assert fetch.call_count == 2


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


def test_window_with_exact_start_is_not_narrowed() -> None:
    fetched: list[str] = []

    def fetch(names: list[str], period: str) -> dict:
        fetched.append(period)
        return {name: [(datetime.now(timezone.utc), 1.0)] for name in names}

    cache = ObservationCache(fetch, yahoo_auto_interval)
    cache.load(["A"], "9d@1000")
    cache.load(["A"], "9d@2000")

    assert fetched == ["9d@1000", "9d@2000"]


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
    again, _, _ = snapshots.load(["A"], refresh=True)
    assert snapshots.fetched_at[again] > fetched
