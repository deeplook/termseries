"""Shared Typer declarations for source time windows."""

from __future__ import annotations

from typing import Annotated

import typer

from termseries.cli.validation import _validate_first, _validate_period

MarketLastOption = Annotated[
    str | None,
    typer.Option(
        "--last",
        "--period",
        help="Rolling window ending now (e.g. 7d, 2w, 3mo, max)",
        callback=_validate_period,
    ),
]
LastOption = Annotated[
    str | None,
    typer.Option(
        "--last",
        "--period",
        help="Rolling window ending now (e.g. 7d, 2w, max)",
        callback=_validate_period,
    ),
]
CsvLastOption = Annotated[
    str | None,
    typer.Option(
        "--last",
        "--period",
        help=(
            "Rolling window ending now (e.g. 7d, 2w). The default, auto, fits "
            "the axis to the data; max shows all data with the axis up to now"
        ),
        callback=_validate_period,
    ),
]
FromOption = Annotated[str | None, typer.Option("--from", help="Inclusive start time")]
ToOption = Annotated[
    str | None, typer.Option("--to", help="Inclusive end time (default: now)")
]
FirstOption = Annotated[
    str | None,
    typer.Option(
        "--first",
        help="Data-anchored duration; can change when history is backfilled",
        callback=_validate_first,
    ),
]
