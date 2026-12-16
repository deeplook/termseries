"""Yahoo Finance prices."""

from __future__ import annotations

from datetime import datetime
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
from termseries.types import Mode, TimeAxis, YahooInterval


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
    time_axis: Annotated[
        TimeAxis,
        typer.Option(
            help=(
                "Calendar time, or trading time: removes closed US market hours "
                "(US stocks and ETFs; needs an intraday --interval and no --first)"
            )
        ),
    ] = TimeAxis.calendar,
    extended_hours: Annotated[
        bool,
        typer.Option(
            "--extended-hours",
            help="Include pre-market and after-hours prices (intraday only)",
        ),
    ] = False,
) -> None:
    """Fetch and plot stock data from Yahoo Finance."""
    from termseries.cli import fetch_yahoo_series

    opts = get_config(ctx)
    tz = opts.tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=tz
    )
    if interval.value == "auto":
        resolved = yahoo_auto_interval(period)
    else:
        resolved = interval.value
    interval_label = "Daily" if resolved == "1d" else resolved
    trading = time_axis == TimeAxis.trading
    if trading and (opts.interactive or opts.browser.serve or opts.browser.controls):
        raise typer.BadParameter(
            "--time-axis trading supports one-shot charts only; "
            "--interactive, --serve, and --controls are not supported."
        )
    if trading and opts.chart.mode in (
        Mode.relative,
        Mode.seasonal,
        Mode.ridge,
        Mode.rank,
        Mode.aligned,
    ):
        raise typer.BadParameter(
            "This chart mode does not support --time-axis trading."
        )
    if trading and first:
        raise typer.BadParameter(
            "--time-axis trading does not support --first: Yahoo has no intraday "
            "history from a ticker's first day."
        )
    if trading and to and not from_:
        raise typer.BadParameter("--time-axis trading needs --from with --to.")
    if trading and resolved == "1d":
        raise typer.BadParameter(
            "--time-axis trading needs an intraday --interval, such as 5m or 60m."
        )
    if extended_hours and resolved == "1d":
        raise typer.BadParameter(
            "--extended-hours needs an intraday --interval, such as 5m or 60m."
        )
    sessions: dict[str, list[tuple[datetime, datetime]]] | None = (
        {} if trading else None
    )

    fetch = partial(fetch_yahoo_series, interval=interval.value, tz=tz)
    if extended_hours:
        fetch = partial(fetch, include_pre_post=True)
    if sessions is not None:
        fetch = partial(fetch, trading_sessions=sessions)
    _run_source(
        ctx,
        tickers,
        period,
        fetch,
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
        trading_sessions=sessions,
    )
