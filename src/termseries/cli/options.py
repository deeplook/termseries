"""Global Typer options and cross-option constraints."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from termseries.cli.config import _configure_mode, _configure_size, _output_defaults
from termseries.cli.diagnostics import _debug_echo
from termseries.cli.validation import (
    _parse_reload,
    _validate_cycle,
    _validate_gaps,
    _validate_output,
    _validate_protocol,
    _validate_theme,
    _validate_tz,
)
from termseries.types import Backend, ColorCycle, LineStyle, Mode


def _version_callback(value: bool) -> None:
    if value:
        from importlib.metadata import version

        typer.echo(f"termseries {version('termseries')}")
        raise typer.Exit()


def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show version and exit",
            callback=_version_callback,
            is_eager=True,
            rich_help_panel="General",
        ),
    ] = False,
    backend: Annotated[
        Backend,
        typer.Option(help="Rendering backend", rich_help_panel="Backend"),
    ] = Backend.matplotlib,
    port: Annotated[
        int | None,
        typer.Option(min=0, max=65535, help="Local viewer port (default: a free port)"),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option(help="Viewer bind address (default: 127.0.0.1; requires --serve)"),
    ] = None,
    serve: Annotated[
        bool,
        typer.Option(
            help="Serve a local source viewer with editable tickers "
            "(requires --backend plotly)"
        ),
    ] = False,
    controls: Annotated[
        bool,
        typer.Option(help="Include offline chart controls (requires --backend plotly)"),
    ] = False,
    html_fragment: Annotated[
        bool,
        typer.Option(
            "--html-fragment",
            help="Export an HTML fragment (requires --backend plotly)",
            rich_help_panel="Backend",
        ),
    ] = False,
    open_browser: Annotated[
        bool,
        typer.Option(
            "--open",
            help="Open the saved Plotly chart (requires --backend plotly)",
            rich_help_panel="Backend",
        ),
    ] = False,
    ratio: Annotated[
        str | None,
        typer.Option(
            help=(
                'Aspect ratio "W:H", "fit", or "fill" (fill: chart covers the '
                "whole browser viewport; requires --backend plotly) "
                "(default: 4:1; TUI: fit; pixel dimensions infer it when omitted)"
            ),
            rich_help_panel="Chart",
        ),
    ] = None,
    width: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output width in pixels (not available with --interactive)",
            rich_help_panel="Chart",
        ),
    ] = None,
    height: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output height in pixels (not available with --interactive)",
            rich_help_panel="Chart",
        ),
    ] = None,
    mode: Annotated[
        Mode, typer.Option(help="Chart mode", rich_help_panel="Chart")
    ] = Mode.absolute,
    align: Annotated[
        list[str] | None,
        typer.Option(
            help="Event timestamp: SERIES=ISO_TIMESTAMP (repeat for every series)"
        ),
    ] = None,
    rank_one: Annotated[
        str | None, typer.Option(help="Rank 1 position: top or bottom")
    ] = None,
    rank_ties: Annotated[
        str | None, typer.Option(help="Rank tie connections: dashed or curved")
    ] = None,
    aligned_values: Annotated[
        str | None,
        typer.Option(help="Aligned values: raw or indexed (default indexed)"),
    ] = None,
    ridge_values: Annotated[
        str | None, typer.Option(help="Ridge values: raw, returns, delta")
    ] = None,
    ridge_layout: Annotated[
        str | None, typer.Option(help="Ridge layout: stacked, overlay")
    ] = None,
    cycle: Annotated[
        str | None,
        typer.Option(
            help=(
                'Seasonal cycle length: "year", "quarter", or a duration '
                "(e.g. 90d) -- valid with --mode seasonal or ridge"
            ),
            callback=_validate_cycle,
            rich_help_panel="Chart",
        ),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option(
            help="Custom chart title (default: auto-generated)",
            rich_help_panel="Chart",
        ),
    ] = None,
    legend: Annotated[
        bool,
        typer.Option(
            "--legend/--no-legend",
            help="Show the series legend",
            rich_help_panel="Chart",
        ),
    ] = True,
    colors: Annotated[
        ColorCycle, typer.Option(help="Color cycle", rich_help_panel="Chart")
    ] = ColorCycle.tab10,
    style: Annotated[
        Path | None,
        typer.Option(
            help="Extra .mplstyle file (Matplotlib backend only)",
            rich_help_panel="Chart",
        ),
    ] = None,
    copy: Annotated[
        bool,
        typer.Option(
            "--copy",
            "-c",
            help="Copy chart to clipboard (Matplotlib backend only)",
            rich_help_panel="Output",
        ),
    ] = False,
    interactive: Annotated[
        bool,
        typer.Option(
            "--interactive", "-i", help="Launch TUI", rich_help_panel="Interactive"
        ),
    ] = False,
    reload: Annotated[
        str,
        typer.Option(
            help="Auto-reload: seconds or integer + s/m/h/d (0=off; TUI or --serve)",
            rich_help_panel="Interactive",
        ),
    ] = "0",
    tz: Annotated[
        str,
        typer.Option(
            help='Timezone for x-axis: "UTC", "local", or IANA name',
            callback=_validate_tz,
            rich_help_panel="Chart",
        ),
    ] = "UTC",
    line_style: Annotated[
        LineStyle, typer.Option(help="Line connection style", rich_help_panel="Chart")
    ] = LineStyle.linear,
    gaps: Annotated[
        str,
        typer.Option(
            help='Gap handling: "connect", "show", or duration (e.g. 1h, 30m)',
            callback=_validate_gaps,
            rich_help_panel="Chart",
        ),
    ] = "connect",
    theme: Annotated[
        str | None,
        typer.Option(
            help='Plot theme: "dark", "light", or "auto" (follow terminal, default)',
            callback=_validate_theme,
            rich_help_panel="Chart",
        ),
    ] = None,
    output: Annotated[
        str | None,
        typer.Option(
            help='Output: "auto" (default), "inline", "-" (stdout), or a file path',
            callback=_validate_output,
            rich_help_panel="Output",
        ),
    ] = None,
    protocol: Annotated[
        str | None,
        typer.Option(
            help=(
                'Inline protocol: "auto" (default), "kitty", "iterm2", or '
                '"sixel" (for inline output)'
            ),
            callback=_validate_protocol,
            rich_help_panel="Output",
        ),
    ] = None,
) -> None:
    ctx.ensure_object(dict)
    if interactive and (width is not None or height is not None):
        raise typer.BadParameter("--width/--height cannot be used with --interactive.")
    ctx.obj["backend"] = backend.value
    if port is not None and not serve:
        raise typer.BadParameter("--port requires --serve.")
    if host is not None and not serve:
        raise typer.BadParameter("--host requires --serve.")
    ctx.obj["host"] = host if host is not None else "127.0.0.1"
    ctx.obj["port"] = port or 0
    ctx.obj["serve"] = serve
    controls = controls or serve
    ctx.obj["controls"] = controls
    if controls and (backend != Backend.plotly or html_fragment):
        raise typer.BadParameter(
            "--controls requires --backend plotly and a full HTML document."
        )
    ctx.obj["html_fragment"] = html_fragment
    ctx.obj["open_browser"] = open_browser
    _configure_size(ctx, ratio, width, height, backend, controls, interactive)
    _configure_mode(
        ctx,
        mode,
        rank_ties=rank_ties,
        rank_one=rank_one,
        align=align,
        aligned_values=aligned_values,
        cycle=cycle,
        ridge_values=ridge_values,
        ridge_layout=ridge_layout,
        tz=tz,
    )
    ctx.obj["title"] = title
    ctx.obj["legend"] = legend
    ctx.obj["colors"] = colors.value
    ctx.obj["style"] = style
    ctx.obj["copy"] = copy
    ctx.obj["interactive"] = interactive
    reload_seconds = _parse_reload(reload)
    if reload_seconds and not (interactive or serve):
        raise typer.BadParameter("--reload requires --interactive or --serve.")
    ctx.obj["reload"] = reload_seconds
    ctx.obj["tz"] = tz
    ctx.obj["line_style"] = line_style.value
    ctx.obj["gaps"] = gaps

    theme, output, protocol = _output_defaults(theme, output, protocol)
    ctx.obj.update(theme=theme, output=output, protocol=protocol)
    if html_fragment and backend != Backend.plotly:
        raise typer.BadParameter("--html-fragment requires --backend plotly.")
    if backend == Backend.plotly:
        if (
            interactive
            or (reload_seconds and not serve)
            or copy
            or style
            or output == "inline"
            or protocol != "auto"
        ):
            raise typer.BadParameter(
                "Plotly does not support --interactive, --reload, --copy, --style, "
                "inline output or terminal protocols; use --protocol auto."
            )
        if output not in ("auto", "-") and Path(output).suffix.lower() not in (
            ".html",
            ".htm",
        ):
            raise typer.BadParameter(
                "Plotly output must use a .html or .htm extension."
            )
        if open_browser and output == "-":
            raise typer.BadParameter("--open requires a file output.")
        from termseries.browser import require_plotly

        try:
            require_plotly()
        except RuntimeError as exc:
            raise typer.BadParameter(str(exc)) from None
    elif open_browser:
        raise typer.BadParameter("--open requires --backend plotly.")

    _debug_echo(f"theme={theme} output={output} protocol={protocol}")
    _debug_echo(f"mode={ctx.obj['mode']} ratio={ctx.obj['ratio']} tz={ctx.obj['tz']}")

    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit()
