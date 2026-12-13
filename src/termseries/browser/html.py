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
_TICKS = r"""
const chart = document.getElementById('{plot_id}');
const meta = chart.layout.meta;
const zone = meta.timezone;
const dateFormat = options => new Intl.DateTimeFormat('en-GB',
  {timeZone: zone, ...options});
const partsFormat = dateFormat({year:'numeric', month:'2-digit',
  day:'2-digit', hour:'2-digit', minute:'2-digit', second:'2-digit',
  hourCycle:'h23'});
const parts = value => Object.fromEntries(partsFormat.formatToParts(value)
  .filter(p => p.type !== 'literal').map(p => [p.type, Number(p.value)]));
const wallTime = value => {
  const p = parts(value);
  return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
};
const instant = wall => {
  let value = wall;
  for (let i = 0; i < 4; i++) value += wall - wallTime(value);
  return value;
};
const millis = value => typeof value === 'number' ? value
  : Date.parse(value.replace(' ', 'T') + 'Z');
let busy = false;
let pending = false;
function ticks() {
  if (busy) { pending = true; return; }
  const axis = chart._fullLayout.xaxis;
  const [lo, hi] = axis.range.map(millis);
  const span = hi - lo;
  if (!Number.isFinite(span) || span <= 0) return;
  const count = Math.max(3, Math.min(14, Math.floor(axis._length / 78)));
  const day = 86400000;
  const target = span / count;
  const values = [];
  const steps = [1000, 5000, 15000, 30000, 60000, 300000, 900000,
    1800000, 3600000, 7200000, 10800000, 21600000, 43200000,
    day, 2*day, 7*day, 14*day];
  const step = steps.reduce((best, value) =>
    Math.abs(Math.log(value / target)) < Math.abs(Math.log(best / target))
      ? value : best);
  let calendar = false;
  if (target > 21*day
      || (meta.seasonal && meta.cycle === 'year' && span > 180*day)) {
    calendar = true;
    const months = Math.max(1, target / (30.44*day));
    const stride = months > 120 ? Math.ceil(months / 120)*120
      : [1, 2, 3, 6, 12, 24, 60, 120].reduce((best, value) =>
        Math.abs(Math.log(value / months)) < Math.abs(Math.log(best / months))
          ? value : best);
    const p = parts(lo);
    let month = Math.floor((p.year*12 + p.month - 1) / stride)*stride;
    for (let i = 0; i < 100; i++, month += stride) {
      const t = instant(Date.UTC(Math.floor(month / 12), month % 12, 1));
      if (t > hi) break;
      if (t >= lo) values.push(t);
    }
  } else if (step >= day) {
    let wall = Math.floor(wallTime(lo) / step)*step;
    for (let i = 0; i < 100; i++, wall += step) {
      const t = instant(wall);
      if (t > hi) break;
      if (t >= lo) values.push(t);
    }
  } else {
    const offset = wallTime(lo) - Math.floor(lo / 1000)*1000;
    const first = Math.ceil((lo + offset) / step)*step - offset;
    for (let t = first; t <= hi && values.length < 100; t += step) {
      values.push(t);
    }
  }
  let format;
  if (meta.weekly) {
    const days = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
    format = {format: v => days[((Math.floor(
      (wallTime(v) - Date.UTC(2000,0,1)) / day) % 7) + 7) % 7]};
  } else if (meta.seasonal && meta.cycle !== 'year') {
    format = {format: v => 'Day ' +
      ((wallTime(v) - Date.UTC(2000,0,1)) / day + 1).toFixed(0)};
  } else if (calendar) {
    format = dateFormat(meta.seasonal ? {month:'short'}
      : span > 700*day ? {month:'short', year:'2-digit'} : {month:'short'});
  } else if (span <= 2*day) {
    format = dateFormat({hour:'2-digit', minute:'2-digit', hourCycle:'h23',
      ...(span < 120000 ? {second:'2-digit'} : {})});
  } else {
    format = dateFormat({day:'numeric', month:'short',
      ...(span > 700*day ? {year:'2-digit'} : {})});
  }
  let labels = values.map(v => format.format(v));
  // Distinguish repeated hours at DST without repeating offsets everywhere.
  if (!meta.seasonal && span <= 2*day) {
    labels = labels.map((label, i, all) => {
      if (all.indexOf(label) === all.lastIndexOf(label)) return label;
      const sameDay = values.filter((v, j) => all[j] === label)
        .every(v => parts(v).day === parts(values[i]).day);
      const context = dateFormat(sameDay ? {timeZoneName:'shortOffset'}
        : {day:'numeric', month:'short'});
      const suffix = sameDay ? context.formatToParts(values[i])
        .find(p => p.type === 'timeZoneName').value : context.format(values[i]);
      return label + '<br>' + suffix;
    });
  }
  const years = [parts(lo).year, parts(hi).year];
  const context = meta.seasonal ? chart.layout.xaxis.title.text
    : 'Time (' + zone + ') · ' + (years[0] === years[1]
      ? years[0] : years[0] + '–' + years[1]);
  busy = true;
  Plotly.relayout(chart, {'xaxis.tickmode':'array', 'xaxis.tickangle':0,
    'xaxis.tickvals':values.map(v => new Date(v).toISOString().slice(0, -1)),
    'xaxis.ticktext':labels, 'xaxis.title.text':context})
    .finally(() => {
      busy = false;
      if (pending) { pending = false; ticks(); }
    });
}
chart.on('plotly_relayout', e => {
  if (Object.keys(e).some(k => k.startsWith('xaxis.range')
      || k === 'xaxis.autorange' || k === 'autosize')) ticks();
});
new ResizeObserver(() => ticks()).observe(chart);
ticks();
"""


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
        from termseries.viewer import render_viewer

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
    script = "" if options.get("mode") in ("ridge", "aligned", "rank") else _TICKS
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


def output_html(
    html: str,
    names: list[str],
    ratio: tuple[int, int],
    period: str,
    *,
    output: str = "auto",
    open_browser: bool = False,
) -> None:
    """Write HTML to a file or stdout and optionally open the saved file."""
    if output == "-":
        sys.stdout.write(html)
        return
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
