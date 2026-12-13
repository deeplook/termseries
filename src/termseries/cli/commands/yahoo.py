"""Yahoo Finance prices."""

from __future__ import annotations

from functools import partial
from typing import Annotated

import typer

from termseries.cli.commands.ranges import (
    FirstOption,
    FromOption,
    MarketLastOption,
    ToOption,
)
from termseries.cli.config import get_config
from termseries.cli.pipeline import _run_source
from termseries.cli.validation import _resolve_time_range
from termseries.period import yahoo_auto_interval
from termseries.types import YahooInterval


def yahoo(
    ctx: typer.Context,
    tickers: Annotated[
        list[str], typer.Argument(help="Ticker symbols (e.g. TSLA AAPL)")
    ],
    last: MarketLastOption = None,
    from_: FromOption = None,
    to: ToOption = None,
    first: FirstOption = None,
    interval: Annotated[
        YahooInterval, typer.Option(help="Chart interval (auto picks by period)")
    ] = YahooInterval.auto,
) -> None:
    """Fetch and plot stock data from Yahoo Finance."""
    from termseries.cli import fetch_yahoo_series

    tz = get_config(ctx).tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=tz
    )
    if interval.value == "auto":
        resolved = yahoo_auto_interval(period)
    else:
        resolved = interval.value
    interval_label = "Daily" if resolved == "1d" else resolved

    _run_source(
        ctx,
        tickers,
        period,
        partial(fetch_yahoo_series, interval=interval.value, tz=tz),
        cache_resolution=(
            yahoo_auto_interval
            if interval.value == "auto"
            else lambda p: interval.value
        ),
        fetching_message=f"Fetching {', '.join(tickers)} from Yahoo Finance…",
        debug_msg=(
            f"yahoo: period={period} interval={interval.value} resolved={resolved}"
        ),
        interval_label=interval_label,
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )
