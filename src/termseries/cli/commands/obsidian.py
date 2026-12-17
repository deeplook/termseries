"""Obsidian daily notes."""

from __future__ import annotations

from functools import partial
from typing import Annotated

import typer

from termseries.cli.commands.ranges import FirstOption, FromOption, LastOption, ToOption
from termseries.cli.config import get_config
from termseries.cli.pipeline import _run_source
from termseries.cli.validation import _resolve_time_range
from termseries.timeseries.periods import resolve_tz, xlim_now


def obsidian(
    ctx: typer.Context,
    dirs: Annotated[
        list[str],
        typer.Argument(
            help=(
                "Obsidian daily-notes directories, each suffixed with "
                ":field1,field2 selecting numeric YAML-frontmatter fields "
                "to plot (mandatory -- fields are never auto-expanded)."
            )
        ),
    ],
    last: LastOption = None,
    from_: FromOption = None,
    to: ToOption = None,
    first: FirstOption = None,
    unit: Annotated[str, typer.Option(help="Value unit label")] = "value",
) -> None:
    """Plot numeric YAML-frontmatter fields from Obsidian daily notes."""
    from termseries.cli import fetch_obsidian_series

    tz = get_config(ctx).tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="max", tz=tz
    )
    _run_source(
        ctx,
        dirs,
        period,
        partial(fetch_obsidian_series, tz=tz),
        cache_resolution=lambda p: "raw",
        fetching_message=f"Reading {', '.join(dirs)}…",
        value_unit=unit,
        anchor_now=True,
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )
