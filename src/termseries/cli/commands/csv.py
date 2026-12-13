"""Local CSV files."""

from __future__ import annotations

from functools import partial
from typing import Annotated

import typer

from termseries.cli.commands.ranges import FirstOption, FromOption, LastOption, ToOption
from termseries.cli.config import get_config
from termseries.cli.pipeline import _run_source
from termseries.cli.validation import _resolve_time_range, _validate_resample
from termseries.period import resolve_tz, xlim_now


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
) -> None:
    """Plot time-series data from local CSV files."""
    from termseries.cli import fetch_csv_series
    from termseries.csv_source import _AGGREGATES

    if aggregate not in _AGGREGATES:
        raise typer.BadParameter(f"Unknown aggregate {aggregate!r}.")
    tz = get_config(ctx).tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="max", tz=tz
    )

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
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )
