"""Yahoo Finance data source."""

from __future__ import annotations

import logging
import math
import random
import time
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from enum import Enum
from typing import Any

import requests

from termseries.timeseries.periods import (
    HISTORY_START,
    filter_period,
    open_window_start,
    parse_period,
    past_window_bounds,
    resolve_tz,
)
from termseries.timeseries.trading import UTC, Interval, merge_intervals
from termseries.types import TimeSeries

# Yahoo-native ranges in ascending order of duration.
_YAHOO_NATIVE_RANGES: list[tuple[str, timedelta]] = [
    ("1d", timedelta(days=1)),
    ("5d", timedelta(days=5)),
    ("1mo", timedelta(days=30)),
    ("3mo", timedelta(days=90)),
    ("6mo", timedelta(days=180)),
    ("1y", timedelta(days=365)),
    ("2y", timedelta(days=730)),
    ("5y", timedelta(days=1825)),
    ("10y", timedelta(days=3650)),
]

_SUPPORTED_EXCHANGES = {"NMS", "NYQ", "ASE", "PCX", "BTS", "NGM", "NCM"}


class YahooInterval(str, Enum):
    auto = "auto"
    m1 = "1m"
    m5 = "5m"
    m15 = "15m"
    m30 = "30m"
    m60 = "60m"
    m90 = "90m"
    d1 = "1d"


_LOGGER = logging.getLogger(__name__)
_RATE_LIMIT_RETRIES = 2
_TICKER_PAUSE = 2
# Native ranges short enough for each interval. A longer one is rejected even
# when the period itself is within Yahoo's limit, so it is requested by date.
_SHORT_RANGES = (
    {"1m": {"1d", "5d"}}
    | dict.fromkeys(("5m", "15m", "30m", "90m"), {"1d", "5d", "1mo"})
    | {"60m": {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y"}}
)


@dataclass(frozen=True)
class YahooChart:
    """Prices and optional raw Yahoo metadata for session validation."""

    points: TimeSeries
    meta: dict[str, Any]


def _retry_delay(response: requests.Response, attempt: int) -> float:
    """Honor Retry-After without shortening the exponential backoff."""
    delay = float(30 * 2**attempt)
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            server_delay = float(retry_after)
        except ValueError:
            try:
                server_delay = (
                    parsedate_to_datetime(retry_after).timestamp() - time.time()
                )
            except (TypeError, ValueError, OverflowError):
                server_delay = 0
        if math.isfinite(server_delay):
            delay = max(delay, server_delay)
    return delay + random.uniform(0, 1)


def _fetch_chart(
    ticker: str,
    period: str,
    interval: str = "1d",
    *,
    include_pre_post: bool = False,
    session: requests.Session | None = None,
    span: tuple[datetime, datetime] | None = None,
) -> YahooChart:
    """Return close prices plus exchange/session metadata for one symbol.

    *span* requests those dates instead of the *period* range ending today.
    """
    requested = f"range={period}"
    wanted = f"period={period}"
    if span is not None:
        first, last = (int(bound.timestamp()) for bound in span)
        requested = f"period1={first}&period2={last + 1}"
        wanted = f"{span[0]:%Y-%m-%d} to {span[1]:%Y-%m-%d}"
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
        f"?{requested}&interval={interval}"
    )
    if include_pre_post:
        url += "&includePrePost=true"
    with requests.Session() if session is None else nullcontext(session) as client:
        for attempt in range(_RATE_LIMIT_RETRIES + 1):
            try:
                resp = client.get(
                    url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15
                )
                if resp.status_code == 422:
                    # Yahoo explains which interval and dates it can serve.
                    error = (resp.json().get("chart") or {}).get("error") or {}
                    if error.get("description"):
                        raise RuntimeError(
                            f"Yahoo Finance request failed for {ticker}: "
                            f"{error['description']}"
                        )
                if resp.status_code != 429:
                    resp.raise_for_status()
                    break
            except requests.RequestException as exc:
                raise RuntimeError(
                    f"Yahoo Finance request failed for {ticker}: {exc}"
                ) from exc
            resp.close()
            if attempt == _RATE_LIMIT_RETRIES:
                raise RuntimeError(
                    f"Yahoo Finance request failed for {ticker}: HTTP 429 "
                    "Too Many Requests after backoff; stop and retry later. "
                    "Smaller ranges cannot fix an IP/client block."
                )
            delay = _retry_delay(resp, attempt)
            _LOGGER.warning(
                "%s: Yahoo returned HTTP 429; retrying in %.1fs (%d/%d).",
                ticker,
                delay,
                attempt + 1,
                _RATE_LIMIT_RETRIES,
            )
            time.sleep(delay)
    payload = resp.json()

    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise RuntimeError(f"{ticker}: unexpected Yahoo response: {payload!r}")

    series = result[0]
    timestamps = series.get("timestamp") or []
    quotes = ((series.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quotes.get("close") or []

    points: list[tuple[datetime, float]] = []
    for ts, close in zip(timestamps, closes, strict=False):
        if close is None:
            continue
        points.append((datetime.fromtimestamp(ts, tz=timezone.utc), float(close)))

    if not points:
        raise RuntimeError(f"{ticker}: no close data returned for {wanted}.")

    return YahooChart(points, series.get("meta") or {})


def _fetch_closes(
    ticker: str,
    period: str,
    interval: str = "1d",
    *,
    include_pre_post: bool = False,
    session: requests.Session | None = None,
) -> list[tuple[datetime, float]]:
    """Compatible price-only API; callers needing sessions use _fetch_chart."""
    return _fetch_chart(
        ticker,
        period,
        interval,
        include_pre_post=include_pre_post,
        session=session,
    ).points


def _session_schedule(
    meta: dict[str, Any], extended: bool
) -> tuple[list[Interval], list[Interval]]:
    """Return (charted sessions, regular sessions) from Yahoo chart metadata."""
    sessions = yahoo_session_intervals(meta, extended=extended)
    if not extended:
        return sessions, sessions
    regular = [
        (
            datetime.fromtimestamp(item["start"], timezone.utc),
            datetime.fromtimestamp(item["end"], timezone.utc),
        )
        for day in meta["tradingPeriods"]["regular"]
        for item in day
    ]
    return sessions, regular


def _validate_schedules(
    schedules: dict[str, tuple[list[Interval], list[Interval]]],
    series: dict[str, TimeSeries],
) -> dict[str, list[Interval]]:
    """Check the combined schedule over the date range the chart observes.

    Yahoo lists a day only once a ticker has traded on it, so early in a session
    some tickers have one day fewer. The days are therefore combined before the
    completeness check; tickers must still agree on every day they share.
    """
    from termseries.timeseries.trading import combine_sessions, validated_us_sessions

    first = min(points[0][0] for points in series.values())
    last = max(points[-1][0] for points in series.values())
    sessions = validated_us_sessions(
        combine_sessions([full for full, _ in schedules.values()]),
        first,
        last,
        combine_sessions([regular for _, regular in schedules.values()]),
    )
    return dict.fromkeys(schedules, sessions)


def fetch_yahoo_series(
    tickers: list[str],
    period: str,
    interval: str = "auto",
    *,
    tz: str = "UTC",
    include_pre_post: bool = False,
    trading_sessions: dict[str, list[tuple[datetime, datetime]]] | None = None,
) -> dict[str, TimeSeries]:
    """Fetch close-price time series from Yahoo Finance for each ticker.

    Returns a dict mapping ticker symbol to its list of (datetime, close) points.
    Tickers are deduplicated and uppercased; order is preserved.

    Non-native Yahoo periods are handled by overfetching the next-larger
    native range and trimming client-side. Past windows, ``max`` and periods
    longer than every native range are requested by date, because Yahoo serves
    ``range=max`` as quarterly bars whatever the interval. *tz* controls which
    timezone to-date periods (ytd/mtd/wtd/dtd/htd) anchor their calendar
    boundary in.
    """
    resolved = yahoo_auto_interval(period) if interval == "auto" else interval
    if include_pre_post and resolved == "1d":
        raise ValueError(
            "--extended-hours needs an intraday --interval, such as 5m or 60m."
        )
    covering = yahoo_covering_range(period)
    span = past_window_bounds(period)
    too_long = covering != period and covering not in _SHORT_RANGES.get(
        resolved, {covering}
    )
    length = parse_period(period)
    if span is None and (length is None or covering == "max" or too_long):
        end = datetime.now(timezone.utc)
        if length is None:
            span = HISTORY_START, end
        else:
            span = open_window_start(period) or end - length, end
    need_trim = span is None and covering != period
    now = datetime.now(timezone.utc) if need_trim else None
    resolved_tz = resolve_tz(tz)

    tickers = list(dict.fromkeys(t.strip().upper() for t in tickers if t.strip()))
    if not tickers:
        raise ValueError(
            "No ticker symbols provided. Pass at least one ticker (e.g. TSLA)."
        )

    result: dict[str, TimeSeries] = {}
    # Per ticker: (all sessions, regular sessions), validated after fetching.
    schedules: dict[str, tuple[list[Interval], list[Interval]]] = {}
    with requests.Session() as session:
        for index, ticker in enumerate(tickers):
            if index:
                time.sleep(_TICKER_PAUSE)
            chart = _fetch_chart(
                ticker,
                covering,
                resolved,
                include_pre_post=include_pre_post,
                session=session,
                span=span,
            )
            points = chart.points
            if span is not None:
                # Yahoo appends the current quote even to a past window.
                points = [p for p in points if span[0] <= p[0] <= span[1]]
                if not points:
                    raise RuntimeError(
                        f"{ticker}: no close data returned for "
                        f"{span[0]:%Y-%m-%d} to {span[1]:%Y-%m-%d}."
                    )
            if need_trim:
                points = filter_period(points, period, reference=now, tz=resolved_tz)
                if not points:
                    raise RuntimeError(
                        f"{ticker}: no data left after trimming to period={period}."
                    )
            if trading_sessions is not None:
                schedules[ticker] = _session_schedule(chart.meta, include_pre_post)
            result[ticker] = points
    if trading_sessions is not None:
        trading_sessions.update(_validate_schedules(schedules, result))
    return result


def yahoo_covering_range(period: str) -> str:
    """Map any period to the smallest Yahoo-native range that covers it.

    Returns ``"max"`` for ``"max"`` or periods exceeding 10 years.
    """
    delta = parse_period(period)
    if delta is None:
        return "max"
    for native_str, native_td in _YAHOO_NATIVE_RANGES:
        if delta <= native_td:
            return native_str
    return "max"


def yahoo_auto_interval(period: str) -> str:
    """Pick a Yahoo interval based on period duration.

    Threshold-based: ``<=1d`` → ``"5m"``, ``<=7d`` → ``"15m"``, else ``"1d"``.
    """
    delta = parse_period(period)
    if delta is None:
        return "1d"
    if open_window_start(period) is not None:
        delta -= timedelta(days=1)
    if delta <= timedelta(days=1):
        return "5m"
    if delta <= timedelta(days=7):
        return "15m"
    return "1d"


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
        sessions = merge_intervals(intervals)
        if len(sessions) != len(periods["regular"]):
            raise ValueError(
                "Yahoo trading-time session days are incomplete or overlapping."
            )
        return sessions
    except (TypeError, KeyError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid Yahoo trading-time session schedule.") from exc
