"""Fetch one source item and store it under a predictable reference."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from typing import Any

from termseries.cli.reports import SOURCES
from termseries.service import plain_errors
from termseries.service.store import Dataset, Store, digest, readable
from termseries.timeseries.windows import filtered_data
from termseries.types import TimeSeries

#: How long a stored copy is used. Files are always read again: it is cheap,
#: and a copy could miss a change.
MAX_AGE = {
    "yahoo": timedelta(minutes=5),
    "polymarket": timedelta(minutes=5),
    "hass": timedelta(minutes=1),
}
_DEFAULT_PERIOD = {"yahoo": "7d", "polymarket": "7d", "hass": "7d"}


@dataclass(frozen=True)
class SeriesReport:
    """Statistics cover the whole series, also when *points* are thinned out."""

    name: str
    unit: str
    count: int
    start: str
    end: str
    first: float
    last: float
    min: float
    max: float
    points: list[tuple[str, float]]
    truncated: bool


@dataclass(frozen=True)
class FetchResult:
    reference: str
    source: str
    item: str
    period: str
    fetched_at: str
    cached: bool
    series: list[SeriesReport]


def fetch(
    store: Store,
    source: str,
    item: str,
    *,
    last: str | None = None,
    first: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    tz: str = "UTC",
    interval: str | None = None,
    outcome: str | None = None,
    refresh: bool = False,
    max_points: int = 500,
) -> FetchResult:
    """Return the observations of *item*, reusing a recent stored copy."""
    from termseries.cli.validation import (
        _resolve_time_range,
        _validate_first,
        _validate_period,
        _validate_tz,
    )

    if source not in SOURCES:
        raise ValueError(f"Unknown source {source!r}. Use {', '.join(SOURCES)}.")
    if not item.strip() or "\x00" in item:
        raise ValueError("Give the symbol, entity or path to fetch.")
    if interval is not None and source not in ("yahoo", "polymarket"):
        raise ValueError("interval only applies to yahoo and polymarket.")
    if outcome is not None and source != "polymarket":
        raise ValueError("outcome only applies to polymarket.")
    with plain_errors():
        _validate_tz(tz)
        period, label, time_range, first_period = _resolve_time_range(
            _validate_period(last),
            _validate_first(first),
            from_date,
            to_date,
            default_last=_DEFAULT_PERIOD.get(source, "max"),
            tz=tz,
        )
    item = _normalize(source, item)
    reference = _reference(source, item, label, tz, interval, outcome)
    now = datetime.now(timezone.utc)
    if not refresh and source in MAX_AGE:
        stored = store.load(reference)
        if stored is not None and now - stored.fetched_at < MAX_AGE[source]:
            return _report(stored, source, True, max_points)

    fetched, interval_label = _observations(source, item, period, tz, interval, outcome)
    series, _ = filtered_data(fetched, time_range, first_period, "connect")
    series = {
        name: [(stamp, value) for stamp, value in points if math.isfinite(value)]
        for name, points in series.items()
    }
    series = {name: points for name, points in series.items() if points}
    if not series:
        raise RuntimeError(f"No observations returned for {item}.")
    dataset = Dataset(
        reference=reference,
        item=item,
        period=label,
        tz=tz,
        interval=interval_label,
        fetched_at=now,
        series=series,
        units=_units(source, item, list(series)),
    )
    store.save(dataset)
    return _report(dataset, source, False, max_points)


def _normalize(source: str, item: str) -> str:
    """Spell equal requests alike, so that they share a reference."""
    from termseries.sources.csv import _parse_csv_arg
    from termseries.sources.obsidian import _parse_obsidian_arg

    item = item.strip()
    if source == "yahoo":
        return item.upper()
    if source == "csv":
        path, columns = _parse_csv_arg(item)
    elif source == "obsidian":
        path, columns = _parse_obsidian_arg(item)
    else:
        return item
    full = str(Path(path).expanduser().resolve())
    return f"{full}:{','.join(columns)}" if columns else full


def _reference(source: str, item: str, label: str, tz: str, *options: Any) -> str:
    name = Path(item).name if source in ("csv", "obsidian") else item
    key = digest(
        {"source": source, "item": item, "period": label, "tz": tz, "options": options}
    )
    return f"{source}/{readable(name, 48)}-{key}"


def _observations(
    source: str,
    item: str,
    period: str,
    tz: str,
    interval: str | None,
    outcome: str | None,
) -> tuple[dict[str, TimeSeries], str]:
    """Fetch *item* as the matching command does. Also name the sampling."""
    from termseries import cli

    if source == "yahoo":
        chosen = _choice(cli.YahooInterval, interval)
        resolved = cli.yahoo_auto_interval(period) if chosen == "auto" else chosen
        fetch_yahoo = partial(cli.fetch_yahoo_series, interval=chosen, tz=tz)
        return fetch_yahoo([item], period), "Daily" if resolved == "1d" else resolved
    if source == "polymarket":
        chosen = _choice(cli.PolymarketInterval, interval)
        resolved = cli.polymarket_auto_interval(period) if chosen == "auto" else chosen
        data = cli.fetch_polymarket_series(
            [item], period, outcome=outcome or "yes", interval=chosen, tz=tz
        )
        return data, resolved
    if source == "hass":
        return cli.fetch_hass_series([item], period, tz=tz), "Daily"
    if source == "csv":
        return cli.fetch_csv_series([item], period, tz=tz), "Daily"
    return cli.fetch_obsidian_series([item], period, tz=tz), "Daily"


def _choice(kind: Any, value: str | None) -> str:
    choices = [member.value for member in kind]
    if value is None:
        return "auto"
    if value not in choices:
        raise ValueError(f"Unknown interval {value!r}. Use {', '.join(choices)}.")
    return value


def _units(source: str, item: str, names: list[str]) -> dict[str, str]:
    from termseries import cli

    if source == "hass":
        known = cli.hass_series_units([item])
        return {name: known.get(name, "value") for name in names}
    # The same labels as on the charts of the command line.
    unit = "USD" if source in ("yahoo", "polymarket") else "value"
    return dict.fromkeys(names, unit)


def thin(points: TimeSeries, limit: int) -> TimeSeries:
    """Pick evenly spaced observations, always with the first and the last."""
    if len(points) <= limit:
        return points
    if limit < 2:
        return points[-limit:] if limit else []
    step = (len(points) - 1) / (limit - 1)
    return [points[round(index * step)] for index in range(limit)]


def _report(
    dataset: Dataset, source: str, cached: bool, max_points: int
) -> FetchResult:
    if max_points < 0:
        raise ValueError("max_points must not be negative.")
    reports = []
    for name, points in dataset.series.items():
        values = [value for _, value in points]
        shown = thin(points, max_points)
        reports.append(
            SeriesReport(
                name=name,
                unit=dataset.units[name],
                count=len(points),
                start=_stamp(points[0][0]),
                end=_stamp(points[-1][0]),
                first=values[0],
                last=values[-1],
                min=min(values),
                max=max(values),
                points=[(_stamp(stamp), value) for stamp, value in shown],
                truncated=len(shown) < len(points),
            )
        )
    return FetchResult(
        reference=dataset.reference,
        source=source,
        item=dataset.item,
        period=dataset.period,
        fetched_at=_stamp(dataset.fetched_at),
        cached=cached,
        series=reports,
    )


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
