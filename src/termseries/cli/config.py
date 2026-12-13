"""Resolve chart sizing, mode settings and output configuration."""

from __future__ import annotations

from datetime import datetime, timezone

import typer

from termseries.cli.validation import _resolve_pixel_size
from termseries.period import parse_time_bound, resolve_tz
from termseries.terminal import (
    _VALID_PROTOCOLS,
    _VALID_THEMES,
    _load_config,
    _parse_ratio,
)
from termseries.types import Backend, Mode


def _configure_size(
    ctx: typer.Context,
    ratio: str | None,
    width: int | None,
    height: int | None,
    backend: Backend,
    controls: bool,
    interactive: bool,
) -> None:
    fill = ratio is not None and ratio.strip().lower() == "fill"
    if fill:
        if backend != Backend.plotly:
            raise typer.BadParameter(
                "--ratio fill requires --backend plotly (it is not available "
                "for bitmap output or --interactive)."
            )
        if controls:
            raise typer.BadParameter(
                "--ratio fill cannot be used with --controls or --serve."
            )
        if width is not None or height is not None:
            raise typer.BadParameter(
                "--ratio fill cannot be used with --width/--height."
            )
    ctx.obj["fill"] = fill
    ratio_option = ratio.strip().lower() if ratio is not None else None
    explicit = (
        _parse_ratio(ratio)
        if ratio is not None and ratio_option not in ("fit", "fill")
        else None
    )
    ctx.obj["ratio_option"] = ratio_option
    ctx.obj["ratio"] = (4, 1) if ratio is None and not interactive else explicit
    ctx.obj["pixel_size"] = _resolve_pixel_size(explicit, width, height)


def _configure_mode(
    ctx: typer.Context,
    mode: Mode,
    *,
    rank_ties: str | None,
    rank_one: str | None,
    align: list[str] | None,
    aligned_values: str | None,
    cycle: str | None,
    ridge_values: str | None,
    ridge_layout: str | None,
    tz: str,
) -> None:
    ctx.obj["mode"] = mode.value
    if rank_ties is not None and (
        mode != Mode.rank or rank_ties not in ("dashed", "curved")
    ):
        raise typer.BadParameter(
            "--rank-ties requires --mode rank and dashed or curved."
        )
    ctx.obj["rank_ties"] = rank_ties or "dashed"
    if rank_one is not None and (
        mode != Mode.rank or rank_one not in ("top", "bottom")
    ):
        raise typer.BadParameter("--rank-one requires --mode rank and top or bottom.")
    ctx.obj["rank_one"] = rank_one or "top"
    if (align or aligned_values is not None) and mode != Mode.aligned:
        raise typer.BadParameter("--align and --aligned-values require --mode aligned.")
    if aligned_values not in (None, "raw", "indexed"):
        raise typer.BadParameter("--aligned-values must be raw or indexed.")
    events = {}
    for entry in align or []:
        name, separator, timestamp = entry.rpartition("=")
        if not separator or not name or name in events:
            raise typer.BadParameter(
                "--align requires unique SERIES=ISO_TIMESTAMP entries."
            )
        try:
            events[name] = parse_time_bound(
                timestamp, now=datetime.now(timezone.utc), tz=resolve_tz(tz)
            )
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
    ctx.obj["align"] = events
    ctx.obj["aligned_values"] = aligned_values or "indexed"
    if mode in (Mode.seasonal, Mode.ridge) and cycle is None:
        cycle = "year"
    if cycle is not None and mode not in (Mode.seasonal, Mode.ridge):
        raise typer.BadParameter("--cycle is only valid with --mode seasonal or ridge.")
    for option, value, choices in (
        ("ridge-values", ridge_values, ("raw", "returns", "delta")),
        ("ridge-layout", ridge_layout, ("stacked", "overlay")),
    ):
        if value is not None and (mode != Mode.ridge or value not in choices):
            raise typer.BadParameter(
                f"--{option} requires --mode ridge and one of {choices}."
            )
    ctx.obj["ridge_values"] = ridge_values or "raw"
    ctx.obj["ridge_layout"] = ridge_layout or "stacked"
    ctx.obj["cycle"] = cycle


def _output_defaults(
    theme: str | None, output: str | None, protocol: str | None
) -> tuple[str, str, str]:
    if theme is not None and output is not None and protocol is not None:
        return theme, output, protocol

    cfg = _load_config()
    if theme is None:
        theme = cfg.get("theme", "auto")
        if theme not in _VALID_THEMES:
            typer.echo(
                f"Warning: invalid theme {theme!r} in termseries.env, using 'auto'",
                err=True,
            )
            theme = "auto"
    if output is None:
        output = cfg.get("output", "auto")
    if protocol is None:
        protocol = cfg.get("protocol", "auto")
        if protocol not in _VALID_PROTOCOLS:
            typer.echo(
                f"Warning: invalid protocol {protocol!r} in termseries.env,"
                " using 'auto'",
                err=True,
            )
            protocol = "auto"
    return theme, output, protocol
