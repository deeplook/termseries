"""Home Assistant sensors."""

from __future__ import annotations

from functools import partial
from typing import Annotated

import typer

from termseries.cli.commands.ranges import FirstOption, FromOption, LastOption, ToOption
from termseries.cli.config import get_config
from termseries.cli.pipeline import _run_source
from termseries.cli.validation import _resolve_time_range
from termseries.timeseries.periods import resolve_tz, xlim_now
from termseries.types import StatisticsPeriod, StatisticType


def hass(
    ctx: typer.Context,
    entities: Annotated[
        list[str], typer.Argument(help="HASS entity IDs (e.g. sensor.temperature)")
    ],
    last: LastOption = None,
    from_: FromOption = None,
    to: ToOption = None,
    first: FirstOption = None,
    unit: Annotated[
        str | None, typer.Option(help="Value unit (auto-detect if omitted)")
    ] = None,
    statistics: Annotated[
        StatisticsPeriod | None,
        typer.Option(
            help=(
                "Plot long-term statistics per hour, day, week or month instead of "
                "recorded states, which Home Assistant purges after 10 days by "
                "default (needs the hass extra)"
            )
        ),
    ] = None,
    statistics_type: Annotated[
        StatisticType | None,
        typer.Option(
            help="Value of each statistics bucket (default: mean); needs --statistics"
        ),
    ] = None,
) -> None:
    """Plot sensor data from a Home Assistant instance.

    Requires HASS_SERVER and HASS_TOKEN environment variables.
    """
    from termseries.cli import (
        _detect_unit,
        expand_entities,
        fetch_hass_series,
        fetch_hass_statistics,
        hass_series_units,
    )

    if statistics_type is not None and statistics is None:
        raise typer.BadParameter("--statistics-type requires --statistics.")

    opts = get_config(ctx)
    try:
        if opts.automation.dry_run:
            resolved_entities, resolved_unit = entities, unit
        else:
            resolved_entities = expand_entities(entities)
            resolved_unit = (
                unit if unit is not None else _detect_unit(resolved_entities[0])
            )
    except (RuntimeError, ValueError) as exc:
        if opts.automation.json_errors:
            raise
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from None

    tz = opts.tz
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=tz
    )
    prefix = ""
    if statistics is None:
        fetch_fn = partial(fetch_hass_series, tz=tz)
    else:
        kind = (statistics_type or StatisticType.mean).value
        fetch_fn = partial(
            fetch_hass_statistics, tz=tz, resolution=statistics.value, kind=kind
        )
        prefix = f"{statistics.value} {kind} statistics of "
    _run_source(
        ctx,
        resolved_entities,
        period,
        fetch_fn,
        cache_resolution=lambda p: "raw",
        fetching_message=(
            f"Fetching {prefix}{', '.join(resolved_entities)} from Home Assistant…"
        ),
        value_unit=resolved_unit,
        unit_resolver=_detect_unit if unit is None else None,
        series_units_fn=(
            partial(hass_series_units, resolved_entities) if unit is None else None
        ),
        anchor_now=True,
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
        statistics=statistics is not None,
    )
