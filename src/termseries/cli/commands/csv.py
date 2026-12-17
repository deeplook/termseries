"""Local CSV files."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Annotated, Any

import typer

from termseries.cli.commands.ranges import FirstOption, FromOption, LastOption, ToOption
from termseries.cli.config import get_config
from termseries.cli.pipeline import _run_source
from termseries.cli.validation import _resolve_time_range, _validate_resample
from termseries.period import resolve_tz, xlim_now
from termseries.trading_time import us_clock
from termseries.types import Market, Mode, TimeAxis, TimeSeries


def csv_cmd(
    ctx: typer.Context,
    files: Annotated[
        list[str],
        typer.Argument(
            help=(
                "CSV file paths (timestamp, value). A CSV with a header "
                "row and multiple value columns plots all of them by "
                "default; append :col1,col2 to a path to plot only "
                "specific columns."
            )
        ),
    ],
    last: LastOption = None,
    from_: FromOption = None,
    to: ToOption = None,
    first: FirstOption = None,
    unit: Annotated[str, typer.Option(help="Value unit label")] = "value",
    resample: Annotated[
        str | None,
        typer.Option(
            help="Reduce into fixed UTC buckets (e.g. 1m, 5m, 1h)",
            callback=_validate_resample,
        ),
    ] = None,
    aggregate: Annotated[
        str,
        typer.Option(
            help="Bucket reducer: mean, median, min, max, sum, count, first, last"
        ),
    ] = "mean",
    time_axis: Annotated[
        TimeAxis,
        typer.Option(
            help=(
                "Calendar time, or trading time: removes closed market hours. "
                "Needs --market; every value must lie inside the sessions"
            )
        ),
    ] = TimeAxis.calendar,
    market: Annotated[
        Market | None,
        typer.Option(
            help=(
                "Market whose sessions apply to --time-axis trading: us is the "
                "NYSE/Nasdaq calendar (stocks, ETFs and indices)"
            )
        ),
    ] = None,
    extended_hours: Annotated[
        bool,
        typer.Option(
            "--extended-hours",
            help="Sessions include pre-market and after-hours (04:00-20:00 New York)",
        ),
    ] = False,
) -> None:
    """Plot time-series data from local CSV files."""
    from termseries.cli import fetch_csv_series
    from termseries.csv_source import _AGGREGATES

    if aggregate not in _AGGREGATES:
        raise typer.BadParameter(f"Unknown aggregate {aggregate!r}.")
    opts = get_config(ctx)
    tz = opts.tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="max", tz=tz
    )
    clock_fn = _trading_clock_fn(opts, time_axis, market, extended_hours)

    _run_source(
        ctx,
        files,
        period,
        partial(fetch_csv_series, tz=tz, resample=resample, aggregate=aggregate),
        # Resampling after trimming changes edge buckets; do not reuse across windows.
        cache_resolution=(lambda p: "raw") if resample is None else None,
        fetching_message=f"Reading {', '.join(files)}…",
        value_unit=unit,
        anchor_now=True,
        # Trading time spans the observations; "now" would leave blank space.
        xlim_fn=(
            None if clock_fn else lambda data: xlim_now(period, data, tz=resolve_tz(tz))
        ),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
        clock_fn=clock_fn,
    )


def _trading_clock_fn(
    opts: Any, time_axis: TimeAxis, market: Market | None, extended_hours: bool
) -> Callable[[dict[str, TimeSeries]], Any] | None:
    """The clock builder for ``--time-axis trading``, after checking the options."""
    if time_axis != TimeAxis.trading:
        if market is not None or extended_hours:
            raise typer.BadParameter(
                "--market and --extended-hours need --time-axis trading."
            )
        return None
    if market is None:
        raise typer.BadParameter(
            "--time-axis trading needs --market (a CSV does not say which "
            "market it belongs to); use --market us for US stocks, ETFs and indices."
        )
    if opts.interactive or opts.browser.serve or opts.browser.controls:
        raise typer.BadParameter(
            "--time-axis trading supports one-shot charts only; "
            "--interactive, --serve, and --controls are not supported."
        )
    if opts.chart.mode in (
        Mode.relative,
        Mode.seasonal,
        Mode.ridge,
        Mode.rank,
        Mode.aligned,
    ):
        raise typer.BadParameter(
            "This chart mode does not support --time-axis trading."
        )
    return partial(us_clock, extended_hours=extended_hours)
