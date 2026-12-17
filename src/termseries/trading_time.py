"""Map verified Yahoo US trading sessions to one sparse shared numeric axis.

Intervals are half-open [start, end). Unknown spans retain calendar duration;
only closures bracketed by consecutive verified sessions are removed.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from math import isfinite
from typing import Any
from zoneinfo import ZoneInfo

from termseries.types import TimeSeries

UTC = timezone.utc
Interval = tuple[datetime, datetime]
_SUPPORTED_EXCHANGES = {"NMS", "NYQ", "ASE", "PCX", "BTS", "NGM", "NCM"}


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Trading-time timestamps must include a timezone.")
    return value.astimezone(UTC)


def _merge(intervals: list[Interval]) -> list[Interval]:
    ordered = sorted((_utc(a), _utc(b)) for a, b in intervals)
    merged: list[Interval] = []
    for start, end in ordered:
        if end <= start:
            raise ValueError("Invalid trading session boundaries.")
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return merged


def yahoo_session_intervals(
    meta: dict[str, Any], *, extended: bool = False
) -> list[Interval]:
    """Use Yahoo's historical session schedule, not currentTradingPeriod.

    Covers regular hours, or pre-market through after-hours when *extended*.
    This is restricted to confirmed US stocks/ETFs in New York time. Yahoo's
    per-response tradingPeriods is required; daily data and other assets are
    refused rather than silently assigned an equity calendar.
    """
    if (
        meta.get("instrumentType") not in {"EQUITY", "ETF"}
        or meta.get("exchangeTimezoneName") != "America/New_York"
        or meta.get("exchangeName") not in _SUPPORTED_EXCHANGES
    ):
        raise ValueError(
            "Yahoo trading-time axis supports confirmed US equities/ETFs only."
        )
    periods = meta.get("tradingPeriods")
    # Regular-only responses list the days; pre/post responses key them by kind.
    if not extended and isinstance(periods, list):
        periods = {"regular": periods}
    if not isinstance(periods, dict) or not periods.get("regular"):
        raise ValueError(
            "Yahoo session schedule is missing; use intraday data or calendar time."
        )
    names = ("pre", "regular", "post") if extended else ("regular",)
    if not all(isinstance(periods.get(name), list) for name in names):
        raise ValueError("Yahoo trading-time pre/regular/post schedule is incomplete.")
    if len({len(periods[name]) for name in names}) != 1:
        raise ValueError("Yahoo trading-time session days are incomplete.")
    try:
        intervals = [
            (
                datetime.fromtimestamp(item["start"], UTC),
                datetime.fromtimestamp(item["end"], UTC),
            )
            for name in names
            for day in periods[name]
            for item in day
        ]
        sessions = _merge(intervals)
        if len(sessions) != len(periods["regular"]):
            raise ValueError(
                "Yahoo trading-time session days are incomplete or overlapping."
            )
        return sessions
    except (TypeError, KeyError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid Yahoo trading-time session schedule.") from exc


def us_regular_sessions(first_day: date, last_day: date) -> list[Interval]:
    """Return NYSE regular (open, close) instants for each trading day, in UTC.

    ``holidays`` knows which days are closed or shortened, but not the clock
    times, so those are fixed here: 09:30 to 16:00 New York time, or to 13:00
    on half days.
    """
    import holidays

    zone = ZoneInfo("America/New_York")
    years = range(first_day.year, last_day.year + 1)
    closed = holidays.financial_holidays("XNYS", years=years)
    half = holidays.financial_holidays("XNYS", years=years, categories=("half_day",))
    sessions: list[Interval] = []
    day = first_day
    while day <= last_day:
        if day.weekday() < 5 and day not in closed:
            close = time(13) if day in half else time(16)
            sessions.append(
                (
                    datetime.combine(day, time(9, 30), zone).astimezone(UTC),
                    datetime.combine(day, close, zone).astimezone(UTC),
                )
            )
        day += timedelta(days=1)
    return sessions


def us_extended_sessions(first_day: date, last_day: date) -> list[Interval]:
    """Return NYSE extended-hours (open, close) instants for each trading day, in UTC.

    Pre-market starts at 04:00 and after-hours end at 20:00 New York time, or at
    17:00 on half days. Unlike the Yahoo mode, which reads these times from
    Yahoo's response, they are fixed here and only approximate what a venue
    quotes; use them for series that do contain such bars.
    """
    zone = ZoneInfo("America/New_York")
    half_days = {
        a.astimezone(zone).date()
        for a, b in us_regular_sessions(first_day, last_day)
        if b.astimezone(zone).time() == time(13)
    }
    sessions: list[Interval] = []
    for opening, _ in us_regular_sessions(first_day, last_day):
        day = opening.astimezone(zone).date()
        close = time(17) if day in half_days else time(20)
        sessions.append(
            (
                datetime.combine(day, time(4), zone).astimezone(UTC),
                datetime.combine(day, close, zone).astimezone(UTC),
            )
        )
    return sessions


def check_in_sessions(series: dict[str, TimeSeries], sessions: list[Interval]) -> None:
    """Refuse a finite observation that lies outside every session.

    The Yahoo mode removes only closures it can verify; the same holds here, so
    a value on a weekend, a holiday or outside the hours (a 24/7 series such as
    a crypto price, say) is an error, never silently placed. Both ends of a
    session count as inside. Missing bars inside a session are not closures and
    stay visible as gaps.
    """
    merged = _merge(sessions)
    starts = [a for a, _ in merged]
    zone = ZoneInfo("America/New_York")
    for name, points in series.items():
        for stamp, value in points:
            if not isfinite(value):
                continue
            instant = _utc(stamp)
            index = bisect_right(starts, instant) - 1
            if index < 0 or instant > merged[index][1]:
                raise ValueError(
                    f"{name!r} has a value at "
                    f"{instant.astimezone(zone):%Y-%m-%d %H:%M %Z} (New York time), "
                    "outside the US trading sessions; a trading-time axis needs "
                    "every value inside market hours "
                    "(use --extended-hours for pre-market and after-hours bars)."
                )


def us_clock(
    series: dict[str, TimeSeries],
    extended_hours: bool = False,
    bounds: Interval | None = None,
) -> TradingClock:
    """A trading clock for US-market series, from the NYSE calendar.

    Use it for any series that trades on the NYSE or Nasdaq calendar, indices
    included. *bounds* widens the axis beyond the observations (the default);
    a caller that later maps older timestamps with ``clock.position`` has to
    cover them here, since the clock knows no closures before its start.
    Raises ValueError for a value outside the sessions.
    """
    stamps = [
        _utc(stamp)
        for points in series.values()
        for stamp, value in points
        if isfinite(value)
    ]
    if bounds is not None:
        stamps += [_utc(bounds[0]), _utc(bounds[1])]
    if not stamps:
        raise ValueError("Trading-time axis needs observations.")
    zone = ZoneInfo("America/New_York")
    first_day = min(stamps).astimezone(zone).date()
    last_day = max(stamps).astimezone(zone).date()
    build = us_extended_sessions if extended_hours else us_regular_sessions
    sessions = build(first_day, last_day)
    check_in_sessions(series, sessions)  # also covers days with no session at all
    if not sessions:
        raise ValueError("No US trading sessions in the plotted range.")
    return clock_for_series(series, sessions, bounds)


def validated_us_sessions(
    sessions: list[Interval],
    start: datetime | None = None,
    end: datetime | None = None,
    regular: list[Interval] | None = None,
) -> list[Interval]:
    """Verify Yahoo supplies every US exchange day between *start* and *end*.

    Sessions on other days are dropped: a response covering a longer range than
    was plotted stays usable, and unplotted days are never compressed. The NYSE
    calendar validates day coverage and regular hours. Yahoo's historical
    pre/post times remain the authority for extended hours.
    """
    merged = _merge(sessions)
    if not merged:
        raise ValueError("Yahoo trading-time session schedule is missing.")
    zone = ZoneInfo("America/New_York")
    first_day = (start or merged[0][0]).astimezone(zone).date()
    last_day = (end or merged[-1][0]).astimezone(zone).date()
    expected = us_regular_sessions(first_day, last_day)

    def within(intervals: list[Interval]) -> list[Interval]:
        return [
            (a, b)
            for a, b in intervals
            if first_day <= a.astimezone(zone).date() <= last_day
        ]

    merged = within(merged)
    actual = [a.astimezone(zone).date().isoformat() for a, _ in merged]
    if actual != [a.astimezone(zone).date().isoformat() for a, _ in expected]:
        raise ValueError("Yahoo trading-time session schedule is incomplete.")
    if regular is not None and within(_merge(regular)) != expected:
        raise ValueError(
            "Yahoo regular session boundaries mismatch the US exchange calendar."
        )
    return merged


def common_sessions(symbol_sessions: dict[str, list[Interval]]) -> list[Interval]:
    """Require every symbol to report the same complete exchange schedule."""
    if not symbol_sessions:
        raise ValueError("No trading-time session schedule was returned.")
    schedules = [_merge(value) for value in symbol_sessions.values()]
    if any(schedule != schedules[0] for schedule in schedules[1:]):
        raise ValueError(
            "Yahoo ticker trading-time schedules differ; use calendar time."
        )
    return schedules[0]


def combine_sessions(schedules: list[list[Interval]]) -> list[Interval]:
    """Union per-ticker schedules by exchange date, rejecting disagreements."""
    zone = ZoneInfo("America/New_York")
    days: dict[date, Interval] = {}
    for schedule in schedules:
        for start, end in _merge(schedule):
            day = start.astimezone(zone).date()
            if days.setdefault(day, (start, end)) != (start, end):
                raise ValueError(
                    "Yahoo ticker trading-time schedules differ; use calendar time."
                )
    return [days[day] for day in sorted(days)]


class TradingClock:
    """A UTC-to-trading-seconds map shared by all chart series.

    Gaps inside the verified schedule are collapsed. Intervals outside the
    schedule are unknown, not proved closed, so remain elapsed wall time.
    A close and following open have the same coordinate; inverse ticks prefer
    the next open. An actual finite observation inside a proved closure fails.
    """

    def __init__(self, sessions: list[Interval], start: datetime, end: datetime):
        self.start, self.end = _utc(start), _utc(end)
        if self.end < self.start:
            raise ValueError("Invalid trading-time axis bounds.")
        self.sessions = _merge(sessions)
        if not self.sessions:
            raise ValueError("No verified trading-time sessions.")
        self.closed = [
            (a[1], b[0])
            for a, b in zip(self.sessions, self.sessions[1:], strict=False)
            if b[0] > a[1]
        ]
        self.origin_offset = self._raw_position(self.start, sentinel=True)

    def _raw_position(self, instant: datetime, *, sentinel: bool = False) -> float:
        raw = (instant - self.start).total_seconds()
        for close, opening in self.closed:
            if instant >= opening:
                raw -= (opening - close).total_seconds()
            elif instant > close:
                if not sentinel:
                    raise ValueError(
                        "Observation is inside a verified closed market interval."
                    )
                raw -= (instant - close).total_seconds()
                break
        return raw

    def position(self, instant: datetime, *, sentinel: bool = False) -> float:
        instant = _utc(instant)
        return self._raw_position(instant, sentinel=sentinel) - self.origin_offset

    def positions(
        self, instants: list[datetime], *, sentinel: bool = False
    ) -> list[float]:
        """Axis positions of many instants, for a caller that swaps in new data."""
        return [self.position(instant, sentinel=sentinel) for instant in instants]

    def at(self, coordinate: float) -> datetime:
        if not isfinite(coordinate):
            raise ValueError("Invalid trading-time coordinate.")
        instant = self.start + timedelta(seconds=coordinate + self.origin_offset)
        elapsed = timedelta()
        for close, opening in self.closed:
            boundary = (close - self.start) - elapsed
            if coordinate + self.origin_offset >= boundary.total_seconds():
                instant += opening - close
            elapsed += opening - close
        return instant

    def ticks(self, count: int, zone: tzinfo) -> tuple[list[float], list[str]]:
        if count < 2:
            raise ValueError("At least two ticks are required.")
        extent = self.position(self.end, sentinel=True)
        positions = (
            [extent * i / (count - 1) for i in range(count)] if extent else [0.0]
        )
        instants = [self.at(value) for value in positions]
        if extent:
            instants[-1] = self.end
        labels = [value.astimezone(zone).strftime("%b %d %H:%M") for value in instants]
        for index, label in enumerate(labels):
            if labels.count(label) > 1:
                labels[index] += instants[index].astimezone(zone).strftime(" %z")
        return positions, labels


def clock_for_series(
    series: dict[str, TimeSeries],
    sessions: list[Interval],
    bounds: Interval | None = None,
) -> TradingClock:
    stamps = [
        stamp
        for points in series.values()
        for stamp, value in points
        if isfinite(value)
    ]
    if not stamps:
        raise ValueError("Trading-time axis needs observations.")
    start = bounds[0] if bounds else min(stamps)
    end = bounds[1] if bounds else max(stamps)
    clock = TradingClock(sessions, start, end)
    for stamp in stamps:
        clock.position(stamp)
    return clock
