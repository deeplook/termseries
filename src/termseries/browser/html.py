"""Standalone HTML, embeddable fragments and file output."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path
from typing import Any

from termseries.browser.figure import build_figure
from termseries.types import TimeSeries

# Date-axis tick strings are formatted explicitly: Plotly's native ticks do not
# provide an IANA timezone setting. Update after zoom/reset as well as initial load.
_ASSETS = Path(__file__).with_name("assets")
_CHART = "const chart = document.getElementById('{plot_id}');\n"
_TICK_INSTALLER = (_ASSETS / "ticks.js").read_text(encoding="utf-8")
_TICKS = _CHART + _TICK_INSTALLER + "\ninstallTicks(chart);\n"


# Page backgrounds for ``fill``: match the chart's paper color so no strip shows.
_FILL_BACKGROUND = {"dark": "#111", "light": "#fff"}


def _fill_style(theme: str) -> str:
    """Return the full-document ``<style>`` that lets the chart fill the screen."""
    css = "html,body{margin:0;height:100%;overflow:hidden;"
    if theme == "auto":
        # Light by default; the chart script switches to black on dark systems.
        return (
            f"<style>{css}background:{_FILL_BACKGROUND['light']}}}"
            "@media (prefers-color-scheme:dark){html,body{background:#000}}</style>"
        )
    return f"<style>{css}background:{_FILL_BACKGROUND[theme]}}}</style>"


def render_html(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period_label: str,
    **options: Any,
) -> str:
    """Return an offline HTML document or an embeddable chart with Plotly.js.

    ``series`` maps names to sorted, timezone-aware datetime/value observations.
    ``ratio`` is an explicit (width, height) aspect ratio and ``period_label``
    describes the selected period. No data is fetched and no files are written.

    Set ``html_fragment=True`` to omit document wrappers and size the chart
    relative to its host container. ``fit=True`` uses viewport height instead.
    ``fill=True`` makes the chart cover the whole viewport (full document, with
    a zero-margin themed page) or its container (fragment, whose parent needs a
    height); it cannot be combined with ``controls`` or ``pixel_size``.
    ``pixel_size=(width, height)`` sets explicit CSS pixel dimensions.
    Other keyword options are forwarded to :func:`build_figure`, including
    mode, theme, tz, title, units, line style, legend and initial time bounds.

    Callers prepare temporal gaps and seasonal wrapping before this function;
    numerical mode transformations are applied by the renderer itself.
    """
    controls = options.pop("controls", False)
    if controls:
        if options.get("html_fragment"):
            raise ValueError("Controls require a full HTML document.")
        if options.get("fill"):
            raise ValueError("Controls cannot be combined with fill.")
        from termseries.browser.viewer import render_viewer

        settings = {
            k: v
            for k, v in options.items()
            if k not in ("html_fragment", "fit", "fill", "pixel_size")
        }
        return render_viewer(series, ratio, period_label, settings)
    html_fragment = options.pop("html_fragment", False)
    fit = options.pop("fit", False)
    pixel_size = options.pop("pixel_size", None)
    fill = options.pop("fill", False)
    if fill and pixel_size is not None:
        raise ValueError("fill cannot be combined with pixel_size.")
    fig = build_figure(series, ratio, period_label, **options)
    script = _CHART if options.get("mode") in ("ridge", "aligned", "rank") else _TICKS
    if options.get("theme", "auto") == "auto":
        script += """
const dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
if (dark) Plotly.relayout(chart, {paper_bgcolor: 'black',
  plot_bgcolor: 'black', 'font.color': 'white'});
"""
    if fill:
        width = "100%"
        height = "100%" if html_fragment else "100vh"
    elif pixel_size is not None:
        width, height = (f"{dimension}px" for dimension in pixel_size)
    else:
        width = "100%"
        height = (
            "90vh" if fit else f"max(320px, min(85vh, {100 * ratio[1] / ratio[0]:g}vw))"
        )
    if html_fragment and not fit and not fill and pixel_size is None:
        # Container-query units size the embedded chart relative to its host.
        height = f"max(240px, {100 * ratio[1] / ratio[0]:g}cqw)"
    html = str(
        fig.to_html(
            full_html=not html_fragment,
            include_plotlyjs=True,
            default_width=width,
            default_height=height,
            config={"responsive": True, "displaylogo": False},
            post_script=script,
        )
    )

    if html_fragment and fill:
        # Only inline styles: nothing global that could leak into a host page.
        return '<div style="width:100%;height:100%;min-width:0">' + html + "</div>"
    if html_fragment:
        return (
            '<div style="container-type:inline-size;width:100%;min-width:0">'
            + html
            + "</div>"
        )
    if fill:
        html = html.replace(
            "</head>", _fill_style(options.get("theme", "auto")) + "</head>", 1
        )
    return html


def assemble_viewer(
    controls: str, color_options: str, cycle_options: str, declarations: str
) -> str:
    """Inline the controls, chart library and prepared data in one document."""
    from plotly.offline import get_plotlyjs  # type: ignore[import-untyped]

    template = (_ASSETS / "viewer.html").read_text(encoding="utf-8")
    styles = (_ASSETS / "viewer.css").read_text(encoding="utf-8")
    script = (_ASSETS / "viewer.js").read_text(encoding="utf-8")
    # Insert user data last so values containing template markers stay literal.
    return (
        template.replace("<!--MODES-->", controls)
        .replace("<!--COLORS-->", color_options)
        .replace("<!--CYCLES-->", cycle_options)
        .replace("/*STYLES*/", styles)
        .replace("/*CONTROLS*/", script)
        .replace("/*TICKS*/", _TICK_INSTALLER)
        .replace("<!--PLOTLY-->", "<script>" + str(get_plotlyjs()) + "</script>")
        .replace("/*PAYLOAD*/", declarations)
    )


def output_html(
    html: str,
    names: list[str],
    ratio: tuple[int, int],
    period: str,
    *,
    output: str = "auto",
    open_browser: bool = False,
    quiet: bool = False,
) -> str:
    """Write HTML to a file or stdout and optionally open the saved file."""
    if output == "-":
        sys.stdout.write(html)
        return "-"
    from termseries.render import _auto_output_filename

    path = (
        Path(_auto_output_filename(names, period, ratio)).with_suffix(".html")
        if output == "auto"
        else Path(output)
    )
    try:
        path.write_text(html, encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"Could not write to {path}: {exc}") from exc
    if not quiet:
        print(f"Wrote plot to {path}", file=sys.stderr)
    if open_browser:
        try:
            opened = webbrowser.open(path.resolve().as_uri())
        except webbrowser.Error:
            opened = False
        if not opened:
            print(
                f"Could not open browser; open {path.resolve()} manually.",
                file=sys.stderr,
            )
    return str(path)
