"""Bind source-specific fetches, snapshots and view callbacks to the local viewer."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import typer

from termseries.cache import ObservationCache
from termseries.window import TimeRange, filtered_data


def serve_source(
    ctx: typer.Context,
    items: list[str],
    period: str,
    observation_cache: ObservationCache,
    *,
    display_period: str,
    unit_resolver: Callable[[str], str] | None,
    value_unit: str | None,
    interval_label: str | None,
    time_range: TimeRange | None,
    first_period: str | None,
) -> None:
    opts = ctx.obj
    from termseries.browser import render_html
    from termseries.cache import ViewerSnapshots
    from termseries.viewer import prepare_view, select_view
    from termseries.viewer_server import serve_viewer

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
        data, limits = filtered_data(fetched, time_range, first_period, opts["gaps"])
        return render_html(
            data,
            opts["ratio"] or (4, 1),
            display_period,
            controls=True,
            live=True,
            xlim=limits,
            reload_interval=opts["reload"],
            source=ctx.info_name or "source",
            source_inputs=symbols,
            snapshot=snapshot,
            mode=opts["mode"],
            cycle=opts["cycle"],
            color_cycle=opts["colors"],
            tz=opts["tz"],
            theme=opts["theme"],
            line_style=opts["line_style"],
            show_legend=opts["legend"],
            title=opts["title"],
            rank_ties=opts["rank_ties"],
            rank_one=opts["rank_one"],
            ridge_values=opts["ridge_values"],
            ridge_layout=opts["ridge_layout"],
            aligned_values=opts["aligned_values"],
            align=opts["align"] if symbols == items else None,
            value_unit=resolved_unit,
            interval_label=interval_label or "Daily",
        )

    def render_view(symbols: list[str], state: dict[str, Any]) -> dict[str, Any]:
        token = state.get("snapshot")
        if token is not None and not isinstance(token, str):
            raise ValueError("Invalid data snapshot.")
        _, fetched, units = snapshots.load(symbols, snapshot=token)
        data, limits = filtered_data(fetched, time_range, first_period, opts["gaps"])
        selected, settings = select_view(data, state)
        settings.update(
            xlim=limits,
            tz=opts["tz"],
            color_cycle=opts["colors"],
            title=opts["title"],
            value_unit=live_unit({name: units[name] for name in selected}),
            interval_label=interval_label or "Daily",
            align={name: opts["align"][name] for name in selected}
            if symbols == items and opts["align"]
            else None,
        )
        return prepare_view(selected, opts["ratio"] or (4, 1), display_period, settings)

    try:
        serve_viewer(
            render_live,
            items,
            opts["open_browser"],
            port=opts["port"],
            host=opts["host"],
            view=render_view,
            source=ctx.info_name or "source",
            refresh=lambda inputs: render_live(inputs, refresh=True),
        )
    except OSError as exc:
        raise typer.BadParameter(
            f"Cannot start viewer on port {opts['port']}: {exc}"
        ) from exc
