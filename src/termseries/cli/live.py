"""Bind source-specific fetches, snapshots and view callbacks to the local viewer."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import typer

from termseries.cli.config import CliConfig
from termseries.cli.validation import _reload_minimum
from termseries.timeseries.cache import ObservationCache
from termseries.timeseries.windows import TimeRange, filtered_data


def serve_source(
    opts: CliConfig,
    items: list[str],
    period: str,
    observation_cache: ObservationCache,
    *,
    source: str,
    display_period: str,
    unit_resolver: Callable[[str], str] | None,
    value_unit: str | None,
    interval_label: str | None,
    time_range: TimeRange | None,
    first_period: str | None,
) -> None:
    from termseries.browser import render_html
    from termseries.browser.server import serve_viewer
    from termseries.browser.snapshots import ViewerSnapshots
    from termseries.browser.viewer import prepare_view, select_view

    snapshots = ViewerSnapshots(observation_cache, period, unit_resolver, value_unit)

    def live_unit(units: dict[str, str]) -> str:
        distinct = set(units.values())
        if len(distinct) > 1:
            raise ValueError(
                "Incompatible sensor units: "
                + ", ".join(sorted(distinct))
                + ". Select sensors with matching units. "
                "--unit labels data; it does not convert it."
            )
        return next(iter(distinct), value_unit or "USD")

    def render_live(symbols: list[str], refresh: bool = False) -> str:
        snapshot, fetched, units = snapshots.load(symbols, refresh=refresh)
        resolved_unit = live_unit(units)
        data, limits = filtered_data(fetched, time_range, first_period, opts.gaps)
        return render_html(
            data,
            opts.size.ratio or (4, 1),
            display_period,
            controls=True,
            live=True,
            xlim=limits,
            reload_interval=opts.reload_seconds,
            reload_minimum=_reload_minimum(source),
            fetched_at=snapshots.fetched_at[snapshot].isoformat(),
            source=source,
            source_inputs=symbols,
            snapshot=snapshot,
            mode=opts.chart.mode.value,
            baseline=opts.chart.baseline,
            cycle=opts.chart.cycle,
            color_cycle=opts.colors.value,
            tz=opts.tz,
            theme=opts.theme,
            line_style=opts.line_style.value,
            show_legend=opts.legend,
            title=opts.title,
            rank_ties=opts.chart.rank_ties,
            rank_one=opts.chart.rank_one,
            ridge_values=opts.chart.ridge_values,
            ridge_layout=opts.chart.ridge_layout,
            aligned_values=opts.chart.aligned_values,
            align=dict(opts.chart.align) if symbols == items else None,
            value_unit=resolved_unit,
            interval_label=interval_label or "Daily",
        )

    def render_view(symbols: list[str], state: dict[str, Any]) -> dict[str, Any]:
        token = state.get("snapshot")
        if token is not None and not isinstance(token, str):
            raise ValueError("Invalid data snapshot.")
        _, fetched, units = snapshots.load(symbols, snapshot=token)
        data, limits = filtered_data(fetched, time_range, first_period, opts.gaps)
        selected, settings = select_view(data, state)
        settings.update(
            xlim=limits,
            tz=opts.tz,
            color_cycle=opts.colors.value,
            title=opts.title,
            value_unit=live_unit({name: units[name] for name in selected}),
            interval_label=interval_label or "Daily",
            align={name: opts.chart.align[name] for name in selected}
            if symbols == items and opts.chart.align
            else None,
        )
        return prepare_view(
            selected, opts.size.ratio or (4, 1), display_period, settings
        )

    options: dict[str, Any] = {}
    if opts.output == "pane":
        from termseries.terminal.panes import browser

        # The start page only wraps the chart in a frame, which would hide the
        # controls from an agent that works with the page.
        options["opener"] = lambda url: browser.present(
            url + "chart", opts.pane, opts.automation.quiet
        )
    try:
        serve_viewer(
            render_live,
            items,
            opts.browser.open_browser,
            quiet=opts.automation.quiet,
            port=opts.browser.port,
            host=opts.browser.host,
            view=render_view,
            source=source,
            refresh=lambda inputs: render_live(inputs, refresh=True),
            **options,
        )
    except OSError as exc:
        raise typer.BadParameter(
            f"Cannot start viewer on port {opts.browser.port}: {exc}"
        ) from exc
