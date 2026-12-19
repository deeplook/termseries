"""Interactive terminal entry points. Load Textual only for interactive use."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from termseries.render import _render_png as _render_png
from termseries.terminal.clipboard import _copy_to_clipboard as _copy_to_clipboard
from termseries.terminal.environment import _is_ghostty as _is_ghostty
from termseries.tui.watch import WatchPolicy
from termseries.types import TimeSeries


@dataclass(frozen=True)
class TuiConfig:
    """Launch settings shared by the controls and chart refresh path."""

    initial_columns: list[str] | None = None
    _: KW_ONLY
    period_choices: list[str]
    period: str | None = None
    ratio: tuple[int, int] | None = None
    mode: str | None = None
    baseline: str = "start"
    cycle: str | None = None
    align: dict[str, datetime] | None = None
    aligned_values: str = "indexed"
    rank_ties: str = "dashed"
    rank_one: str = "top"
    ridge_values: str = "raw"
    ridge_layout: str = "stacked"
    colors: str | None = None
    fetch_fn: Callable[[list[str], str], dict[str, TimeSeries]]
    cache_resolution: Callable[[str], str] | None = None
    value_unit: str = "USD"
    style_override: Path | None = None
    reload_interval: int = 0
    watch: WatchPolicy | None = None
    watch_notice: str | None = None
    tz: str = "UTC"
    line_style: str = "linear"
    anchor_now: bool = False
    theme: str = "auto"
    gaps: str = "connect"
    initial_range: tuple[datetime | None, datetime | None] | None = None
    initial_range_label: str | None = None
    title: str | None = None
    legend: bool = True
    legend_loc: str = "auto"


def _build_app(initial_columns: list[str] | None = None, **options: Any) -> Any:
    """Build an isolated app for interactive use or Textual's run_test."""
    from termseries.tui.app import TermSeriesApp

    return TermSeriesApp(TuiConfig(initial_columns, **options), ghostty=_is_ghostty())


def _run_interactive(initial_columns: list[str] | None = None, **options: Any) -> None:
    """Launch the Textual viewer with the same options as _build_app."""
    _build_app(initial_columns, **options).run()
