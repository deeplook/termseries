"""Polymarket history."""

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
from termseries.sources.polymarket import (
    polymarket_auto_interval,
    polymarket_covering_range,
)
from termseries.types import PolymarketInterval


def polymarket(
    ctx: typer.Context,
    markets: Annotated[
        list[str],
        typer.Argument(
            help="Market slugs (e.g. will-bitcoin-reach-55k-in-december-2026)"
        ),
    ],
    last: MarketLastOption = None,
    from_: FromOption = None,
    to: ToOption = None,
    first: FirstOption = None,
    outcome: Annotated[
        str,
        typer.Option(
            help='Outcome label to chart, usually "yes" or "no" for binary markets'
        ),
    ] = "yes",
    interval: Annotated[
        PolymarketInterval,
        typer.Option(help="Aggregation interval (auto picks by period)"),
    ] = PolymarketInterval.auto,
    fidelity: Annotated[
        int,
        typer.Option(
            min=1, help="Data fidelity in minutes for the Polymarket history API"
        ),
    ] = 1,
) -> None:
    """Fetch and plot market price data from Polymarket."""
    from termseries.cli import fetch_polymarket_series

    tz = get_config(ctx).tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=tz
    )
    resolved = (
        polymarket_auto_interval(period) if interval.value == "auto" else interval.value
    )

    _run_source(
        ctx,
        markets,
        period,
        partial(
            fetch_polymarket_series,
            outcome=outcome,
            interval=interval.value,
            fidelity=fidelity,
            tz=tz,
        ),
        cache_resolution=(
            polymarket_covering_range
            if interval.value == "auto"
            else lambda p: interval.value
        ),
        fetching_message=f"Fetching {', '.join(markets)} from Polymarket…",
        debug_msg=(
            f"polymarket: period={period} interval={interval.value} resolved={resolved}"
        ),
        interval_label=resolved,
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )
