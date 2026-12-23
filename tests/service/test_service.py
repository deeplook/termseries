"""The fetch, plot and compare functions behind the MCP server."""

from __future__ import annotations

import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from PIL import Image

from termseries.service import comparing, fetching
from termseries.service.comparing import compare
from termseries.service.fetching import fetch, thin
from termseries.service.plotting import plot
from termseries.service.store import Store
from termseries.types import Mode, TimeSeries

START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def daily(*values: float) -> TimeSeries:
    return [(START + timedelta(days=i), value) for i, value in enumerate(values)]


@pytest.fixture()
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "data")


def csv_ref(store: Store, tmp_path: Path, name: str, values: list[float]) -> str:
    path = tmp_path / f"{name}.csv"
    rows = [f"{stamp:%Y-%m-%d},{value}" for stamp, value in daily(*values)]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return fetch(store, "csv", str(path)).reference


# --- fetch ------------------------------------------------------------------


def test_fetch_reports_and_stores(store: Store, tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("2024-01-01,1\n2024-01-02,3\n2024-01-03,2\n", encoding="utf-8")
    result = fetch(store, "csv", str(path), max_points=2)
    (series,) = result.series
    assert (series.count, series.first, series.last) == (3, 1, 2)
    assert (series.min, series.max) == (1, 3)
    assert series.points == [("2024-01-01T00:00:00Z", 1), ("2024-01-03T00:00:00Z", 2)]
    assert series.truncated
    stored = store.load(result.reference)
    assert stored is not None
    assert [value for _, value in stored.series[series.name]] == [1, 3, 2]


def test_storage_is_private_and_ignored(store: Store, tmp_path: Path) -> None:
    csv_ref(store, tmp_path, "a", [1, 2])
    assert (store.root / ".gitignore").read_text() == "*\n"
    (record,) = store.root.glob("series/csv/*.json")
    if sys.platform == "win32":
        return  # Windows has no POSIX permission bits to check.
    for path in (store.root, record.parent):
        assert stat.S_IMODE(path.stat().st_mode) == 0o700
    assert stat.S_IMODE(record.stat().st_mode) == 0o600


def test_existing_root_gets_no_gitignore(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    csv_ref(Store(root), tmp_path, "a", [1, 2])
    assert not (root / ".gitignore").exists()


def test_recent_copy_is_reused(store: Store) -> None:
    with patch(
        "termseries.cli.fetch_yahoo_series", return_value={"AAPL": daily(1, 2)}
    ) as provider:
        a = fetch(store, "yahoo", "aapl", last="max")
        b = fetch(store, "yahoo", " AAPL ", last="max")
        assert (a.cached, b.cached) == (False, True)
        assert a.reference == b.reference
        assert fetch(store, "yahoo", "AAPL", last="1y").reference != a.reference
        assert provider.call_count == 2
        assert not fetch(store, "yahoo", "AAPL", last="max", refresh=True).cached
        with patch.dict(fetching.MAX_AGE, yahoo=timedelta(0)):
            assert not fetch(store, "yahoo", "AAPL", last="max").cached


def test_changed_file_is_read_again(store: Store, tmp_path: Path) -> None:
    first = csv_ref(store, tmp_path, "a", [1, 2])
    assert csv_ref(store, tmp_path, "a", [1, 5]) == first
    stored = store.load(first)
    assert stored is not None
    assert list(stored.series.values())[0][-1][1] == 5


def test_hass_units(store: Store) -> None:
    with (
        patch("termseries.cli.fetch_hass_series", return_value={"sensor.t": daily(1)}),
        patch("termseries.cli.hass_series_units", return_value={"sensor.t": "°C"}),
    ):
        assert fetch(store, "hass", "sensor.t").series[0].unit == "°C"


def test_polymarket_passes_its_options(store: Store) -> None:
    data = {"will-it-rain": daily(0.4, 0.6)}
    with patch("termseries.cli.fetch_polymarket_series", return_value=data) as provider:
        yes = fetch(store, "polymarket", "will-it-rain", last="max")
        no = fetch(
            store, "polymarket", "will-it-rain", last="max", outcome="no", interval="1d"
        )
    assert provider.call_args_list[0].args[0] == ["will-it-rain"]
    assert [call.kwargs["outcome"] for call in provider.call_args_list] == ["yes", "no"]
    assert provider.call_args_list[1].kwargs["interval"] == "1d"
    assert yes.reference != no.reference
    assert yes.series[0].last == 0.6
    stored = store.load(no.reference)
    assert stored is not None
    assert stored.interval == "1d"


def test_obsidian_notes(store: Store, tmp_path: Path) -> None:
    notes = tmp_path / "Daily"
    notes.mkdir()
    for day, mood in ((1, 3), (2, 5)):
        text = f"---\nmood: {mood}\nweight: 70\n---\n"
        (notes / f"2024-01-0{day}.md").write_text(text, encoding="utf-8")
    result = fetch(store, "obsidian", f"{notes}:mood")
    (series,) = result.series
    assert "mood" in series.name
    assert (series.count, series.first, series.last) == (2, 3, 5)
    assert result.reference.startswith("obsidian/Daily")


def test_values_that_are_not_finite_are_dropped(store: Store) -> None:
    data = {"AAPL": daily(1, float("nan"), 2)}
    with patch("termseries.cli.fetch_yahoo_series", return_value=data):
        assert fetch(store, "yahoo", "AAPL", last="max").series[0].count == 2


@pytest.mark.parametrize(
    ("source", "options"),
    [
        ("nowhere", {}),
        ("csv", {"interval": "1d"}),
        ("yahoo", {"outcome": "yes"}),
        ("yahoo", {"interval": "7s"}),
        ("yahoo", {"last": "soon"}),
        ("yahoo", {"last": "7d", "from_date": "2024-01-01"}),
        ("yahoo", {"tz": "Mars/Base"}),
    ],
)
def test_bad_requests(store: Store, source: str, options: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        fetch(store, source, "x", **options)
    assert not store.root.exists()


def test_empty_result_is_an_error(store: Store) -> None:
    with (
        patch("termseries.cli.fetch_yahoo_series", return_value={"AAPL": []}),
        pytest.raises((RuntimeError, ValueError)),
    ):
        fetch(store, "yahoo", "AAPL")


@pytest.mark.parametrize(
    "reference",
    ["", "csv/../../etc/passwd", "/etc/passwd", "csv/a", "other/a-0123456789"],
)
def test_references_cannot_leave_the_store(store: Store, reference: str) -> None:
    with pytest.raises(ValueError, match="Invalid reference"):
        store.load(reference)


def test_damaged_record_is_fetched_again(store: Store, tmp_path: Path) -> None:
    reference = csv_ref(store, tmp_path, "a", [1, 2])
    (record,) = store.root.glob("series/csv/*.json")
    record.write_text("{", encoding="utf-8")
    assert store.load(reference) is None
    with pytest.raises(ValueError, match="Call fetch first"):
        plot(store, [reference])


@pytest.mark.parametrize(("limit", "count"), [(0, 0), (1, 1), (2, 2), (7, 7), (99, 50)])
def test_thin(limit: int, count: int) -> None:
    points = daily(*range(50))
    result = thin(points, limit)
    assert len(result) == count
    assert result == sorted(set(result))
    if count:
        assert result[-1] == points[-1]


# --- plot -------------------------------------------------------------------


def test_plot_writes_the_same_file_again(store: Store, tmp_path: Path) -> None:
    a = csv_ref(store, tmp_path, "a", [1, 2, 3])
    first = plot(store, [a], width=600, height=300)
    with Image.open(first.path) as image:
        assert image.size == (600, 300)
    assert plot(store, [a], width=600, height=300).path == first.path
    assert plot(store, [a], width=600, height=301).path != first.path
    assert "+200.00%" in first.summary


@pytest.mark.parametrize("mode", list(Mode))
def test_every_mode(store: Store, tmp_path: Path, mode: Mode) -> None:
    refs = [
        csv_ref(store, tmp_path, name, [offset + i % 7 for i in range(500)])
        for name, offset in (("a", 1), ("b", 3))
    ]
    align = None
    if mode is Mode.aligned:
        align = {"a": "2024-02-01", "b": "2024-03-01"}
    result = plot(store, refs, mode=mode.value, align=align, width=400, height=300)
    assert Path(result.path).stat().st_size > 1000
    assert result.series == ["a", "b"]


def test_two_units_get_two_axes(store: Store) -> None:
    data = {"sensor.t": daily(1, 2), "sensor.h": daily(50, 60)}
    units = {"sensor.t": "°C", "sensor.h": "%"}
    with (
        patch("termseries.cli.fetch_hass_series", return_value=data),
        patch("termseries.cli.hass_series_units", return_value=units),
    ):
        reference = fetch(store, "hass", "sensor.*").reference
    with patch("termseries.cli._render_png", return_value=b"png") as render:
        plot(store, [reference])
    assert render.call_args.kwargs["value_unit"] == "°C"
    assert render.call_args.kwargs["right"] == ("sensor.h",)
    assert render.call_args.kwargs["right_unit"] == "%"


@pytest.mark.parametrize(
    "options",
    [
        {"mode": "pie"},
        {"width": 5},
        {"theme": "pink"},
        {"series": ["zzz"]},
        {"right": ["zzz"]},
        {"cycle": "year"},
        {"baseline": "end"},
        {"mode": "relative"},
    ],
)
def test_bad_plots(store: Store, tmp_path: Path, options: dict[str, Any]) -> None:
    reference = csv_ref(store, tmp_path, "a", [1, 2])
    with pytest.raises(ValueError):
        plot(store, [reference], **options)
    assert not (store.root / "charts").exists()


# --- compare ----------------------------------------------------------------


def test_compare_numbers(store: Store, tmp_path: Path) -> None:
    refs = [
        csv_ref(store, tmp_path, "a", [2, 4, 6, 10]),
        csv_ref(store, tmp_path, "b", [1, 2, 3, 5]),
    ]
    result = compare(store, refs)
    (pair,) = result.pairs
    assert (result.observations, result.resample) == (4, "1d")
    assert pair.correlation == pytest.approx(1)
    assert pair.correlation_of_changes == pytest.approx(1)
    assert pair.ratio is not None
    assert pair.ratio.last == pair.ratio.min == pair.ratio.max == 2
    assert (pair.spread.last, pair.spread.mean) == (5, 2.75)


def test_compare_uses_shared_dates_only(store: Store) -> None:
    data = {"A": daily(1, 2, 3, 4), "B": [p for p in daily(4, 3, 2, 1) if p[1] != 3]}
    with patch("termseries.cli.fetch_yahoo_series", return_value=data):
        reference = fetch(store, "yahoo", "A", last="max").reference
    result = compare(store, [reference], resample="1d")
    assert result.observations == 3
    assert result.pairs[0].correlation == pytest.approx(-1)


def test_undefined_numbers_are_null_with_a_reason(store: Store, tmp_path: Path) -> None:
    refs = [
        csv_ref(store, tmp_path, "a", [1, 2, 3]),
        csv_ref(store, tmp_path, "b", [0, 0, 0]),
    ]
    (pair,) = compare(store, refs).pairs
    assert pair.correlation is None
    assert pair.ratio is None
    assert pair.changes == "difference"
    assert len(pair.notes) == 2


def test_compare_needs_two_overlapping_series(store: Store, tmp_path: Path) -> None:
    a = csv_ref(store, tmp_path, "a", [1, 2])
    with pytest.raises(ValueError, match="2 to 10"):
        compare(store, [a])
    late = tmp_path / "late.csv"
    late.write_text("2025-01-01,1\n2025-01-02,2\n", encoding="utf-8")
    b = fetch(store, "csv", str(late)).reference
    with pytest.raises(ValueError, match="share no observations"):
        compare(store, [a, b])


def test_correlation_of_a_constant_with_rounding_error() -> None:
    assert comparing.correlate([0.1 + 0.2] * 3 + [0.3], [1, 2, 3, 5]) is None
