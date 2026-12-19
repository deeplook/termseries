"""Fetch and render one chart without mutating UI state."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from termseries.chart.choices import split_mode_choice
from termseries.chart.modes.seasonal import prepare_seasonal
from termseries.timeseries.cache import ObservationCache
from termseries.timeseries.periods import resolve_tz, xlim_now
from termseries.timeseries.windows import TimeRange, fetch_window, filtered_data
from termseries.tui import TuiConfig
from termseries.types import TimeSeries


def fetch_period_for(
    period: str, explicit_range: TimeRange | None, now: datetime
) -> str:
    """The period to request from the source for a selection in the app."""
    if explicit_range is None:
        return period
    return fetch_window(explicit_range, now)


def refresh_chart(
    config: TuiConfig,
    observation_cache: ObservationCache,
    columns: list[str],
    period: str,
    *,
    explicit_range: TimeRange | None,
    refresh: bool,
    fetch_period: str | None = None,
    mode: str,
    ratio_tuple: tuple[int, int],
    color_cycle: str | None,
    save_dpi: float,
    warn: Callable[[str], None],
) -> tuple[dict[str, TimeSeries], bytes]:
    from termseries.tui import _render_png

    # A background refresh names the period it stored. Working it out again
    # could give another one for an open range and miss the cache.
    if fetch_period is None:
        fetch_period = fetch_period_for(
            period, explicit_range, datetime.now(timezone.utc)
        )
    data = observation_cache.load(columns, fetch_period, refresh=refresh)
    data, xlim = filtered_data(data, explicit_range, None, config.gaps)
    if xlim is None and config.anchor_now:
        xlim = xlim_now(period, data, tz=resolve_tz(config.tz))
    render_data = data
    render_cycle_count: int | None = None
    if mode == "seasonal":
        # Real-time xlim (explicit_range/config.anchor_now, above)
        # doesn't apply to the synthetic reference-cycle axis;
        # replace it with tight bounds from the wrapped data.
        effective_cycle = config.cycle or "year"
        render_data, render_cycle_count = prepare_seasonal(
            data, effective_cycle, tz=resolve_tz(config.tz)
        )
        if len(render_data) == len(data):
            warn(
                "--cycle is as long as or longer than the data "
                "span; only one chunk was produced per series.",
            )
        all_ts = [dt for series in render_data.values() for dt, _ in series]
        xlim = (min(all_ts), max(all_ts)) if len(all_ts) >= 2 else None
    mode, baseline = split_mode_choice(mode)
    png_bytes = _render_png(
        render_data,
        ratio_tuple,
        period,
        color_cycle=color_cycle,
        mode=mode or "absolute",
        baseline=baseline,
        value_unit=config.value_unit,
        style_override=config.style_override,
        tz=config.tz,
        line_style=config.line_style,
        xlim=xlim,
        theme=config.theme,
        save_dpi=save_dpi,
        align=config.align,
        aligned_values=config.aligned_values,
        rank_ties=config.rank_ties,
        rank_one=config.rank_one,
        ridge_values=config.ridge_values,
        ridge_layout=config.ridge_layout,
        cycle=config.cycle,
        cycle_count=render_cycle_count,
        title=config.title,
        show_legend=config.legend,
        legend_loc=config.legend_loc,
    )
    return data, png_bytes
