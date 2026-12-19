"""Resolve chart sizing, mode settings and output configuration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType

import typer

from termseries.chart.preparation import RIGHT_AXIS_MODES
from termseries.chart.transforms import baseline_date
from termseries.cli.preferences import PreferenceReport
from termseries.cli.validation import _parse_ratio, _resolve_pixel_size
from termseries.terminal.panes.session import PaneOptions
from termseries.timeseries.periods import parse_time_bound, resolve_tz
from termseries.types import Backend, ColorCycle, DataFormat, LineStyle, Mode


@dataclass(frozen=True, slots=True, kw_only=True)
class ChartSize:
    """Resolved dimensions. A missing ratio means fit or fill."""

    ratio: tuple[int, int] | None
    pixel_size: tuple[int, int] | None
    fill: bool
    derive_ratio: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ChartOptions:
    """Validated options for the initial chart mode."""

    mode: Mode
    cycle: str | None
    rank_ties: str
    rank_one: str
    align: Mapping[str, datetime]
    aligned_values: str
    ridge_values: str
    ridge_layout: str
    baseline: str = "start"
    right: tuple[str, ...] = ()
    right_unit: str | None = None
    legend_loc: str = "auto"
    right_legend_loc: str = "auto"
    axes: str = "auto"


@dataclass(frozen=True, slots=True, kw_only=True)
class BrowserOptions:
    serve: bool
    host: str
    port: int
    controls: bool
    html_fragment: bool
    open_browser: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AutomationOptions:
    dry_run: bool
    quiet: bool
    metadata: Path | None
    json_errors: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CliConfig:
    """Settings shared by a single command and its redraws."""

    automation: AutomationOptions
    preferences: PreferenceReport
    backend: Backend
    size: ChartSize
    chart: ChartOptions
    browser: BrowserOptions
    title: str | None
    legend: bool
    colors: ColorCycle
    style: Path | None
    copy: bool
    interactive: bool
    reload_seconds: int
    watch: bool = False
    tz: str
    line_style: LineStyle
    gaps: str
    theme: str
    output: str
    protocol: str
    pane: PaneOptions = PaneOptions()
    data_format: DataFormat | None = None


def validate_trading_axis(opts: CliConfig) -> None:
    """Check the one-shot and mode restrictions shared by CSV and Yahoo."""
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


def get_config(ctx: typer.Context) -> CliConfig:
    """Check the untyped Typer boundary before accessing command settings."""
    if not isinstance(ctx.obj, CliConfig):
        raise RuntimeError("The CLI callback has not initialized the configuration.")
    return ctx.obj


def _configure_size(
    ratio: str | None,
    width: int | None,
    height: int | None,
    backend: Backend,
    controls: bool,
    interactive: bool,
) -> ChartSize:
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
    ratio_option = ratio.strip().lower() if ratio is not None else None
    explicit = (
        _parse_ratio(ratio)
        if ratio is not None and ratio_option not in ("fit", "fill")
        else None
    )
    return ChartSize(
        ratio=(4, 1) if ratio is None and not interactive else explicit,
        pixel_size=_resolve_pixel_size(explicit, width, height),
        fill=fill,
        derive_ratio=ratio_option in (None, "fit"),
    )


def _configure_mode(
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
    baseline: str | None = None,
    right: list[str] | None = None,
    right_unit: str | None = None,
    legend_loc: str = "auto",
    right_legend_loc: str = "auto",
    axes: str = "auto",
) -> ChartOptions:
    if baseline is not None:
        if mode != Mode.indexed:
            raise typer.BadParameter("--baseline requires --mode indexed.")
        try:
            baseline_date(baseline)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
    if rank_ties is not None and (
        mode != Mode.rank or rank_ties not in ("dashed", "curved")
    ):
        raise typer.BadParameter(
            "--rank-ties requires --mode rank and dashed or curved."
        )

    if rank_one is not None and (
        mode != Mode.rank or rank_one not in ("top", "bottom")
    ):
        raise typer.BadParameter("--rank-one requires --mode rank and top or bottom.")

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

    if right_unit is not None and not right:
        raise typer.BadParameter("--right-unit requires --right.")
    if right and mode.value not in RIGHT_AXIS_MODES:
        raise typer.BadParameter(
            "--right requires --mode "
            f"{', '.join(RIGHT_AXIS_MODES[:-1])} or {RIGHT_AXIS_MODES[-1]}."
        )
    if right and len(set(right)) != len(right):
        raise typer.BadParameter("--right names each series once.")

    return ChartOptions(
        mode=mode,
        baseline=baseline or "start",
        cycle=cycle,
        rank_ties=rank_ties or "dashed",
        rank_one=rank_one or "top",
        align=MappingProxyType(events),
        aligned_values=aligned_values or "indexed",
        ridge_values=ridge_values or "raw",
        ridge_layout=ridge_layout or "stacked",
        right=tuple(right or ()),
        right_unit=right_unit,
        legend_loc=legend_loc,
        right_legend_loc=right_legend_loc,
        axes=axes,
    )
