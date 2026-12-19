# Browser charts and Python usage

Install the optional dependencies before selecting the browser renderer:

```sh
pip install 'termseries[browser]'
```

Matplotlib remains the default renderer for PNG and terminal output. Plotly produces
interactive HTML snapshots with hover, zoom, pan, reset, and legend toggles. Fetching
requires whatever connection the source normally uses; the exported HTML works offline.
Changing the visible range does not fetch additional observations.

## Try the browser charts

These interactive examples reuse the indexed comparison, missing-observation gap,
and seasonal overlay from the [renderer gallery](gallery.md). Choose a tab, hover
for exact values, drag to zoom, or toggle a series in the legend. Reset view
restores the initial comparison. All observations are deterministic synthetic data.

<iframe src="../examples/browser-demos.html"
        title="Interactive indexed, gap and seasonal chart examples"
        loading="lazy"
        style="width:100%;height:650px;border:1px solid #dbe1e8;border-radius:8px;"></iframe>

[Open these examples in a separate page](examples/browser-demos.html), or see the
[full static-versus-interactive comparison](examples/browser-examples.html).

## Command line

Options shared by sources go before the source command:

```sh
# Standalone HTML: indexed TSLA and NVDA daily closing prices.
termseries --backend plotly --mode indexed --ratio 16:9 --theme light \
  --output stocks.html --open yahoo --last 1y TSLA NVDA

# Chart fragment for an existing HTML document.
termseries --backend plotly --html-fragment --mode indexed --ratio 16:9 \
  --theme light --output stocks-fragment.html yahoo --last 1y TSLA NVDA
```

`--output auto` creates an automatically named HTML file. `--output -` writes HTML
to stdout, with progress messages on stderr. Explicit paths must end in `.html` or
`.htm`. `--open` opens a saved file and cannot be combined with stdout output.
`--output pane` shows the chart [in a terminal pane](output.md#interactive-charts-in-a-pane).

Browser output does not support `--interactive` (the terminal UI), `--reload`,
`--copy`, Matplotlib `--style` files, inline output, or terminal protocols. Use
`--protocol auto` to override a terminal protocol inherited from configuration.

## Python: render your own observations

`termseries.browser.render_html` returns a string. It does not fetch data, write
files, or open a browser. Its input is a dictionary mapping each series name to a
chronologically sorted list of `(timezone-aware datetime, float)` observations.
Prefer UTC timestamps internally; `tz` controls display and calendar alignment.

This example runs without network access:

```python
from datetime import datetime, timezone
from pathlib import Path

from termseries.browser import render_html

series = {
    "Temperature": [
        (datetime(2026, 1, 1, hour, tzinfo=timezone.utc), value)
        for hour, value in enumerate([20.1, 20.5, 21.2, 20.8])
    ]
}

html = render_html(
    series,
    ratio=(16, 9),
    period_label="Four hourly observations",
    title="Room temperature",
    value_unit="°C",
    theme="light",
    tz="Europe/Berlin",
)
Path("temperature.html").write_text(html, encoding="utf-8")
```

The first three arguments are `series`, `ratio`, and `period_label`; each may also
be passed by keyword. The default result is a complete HTML document. Use
`html_fragment=True` to return a chart `<div>` and its executable scripts without
document-level wrappers.

## Python: TSLA and NVDA indexed to 100

Fetch observations separately, then pass them to the renderer. This example creates
a report with an embedded chart:

```python
from pathlib import Path

from termseries.browser import render_html
from termseries.sources.yahoo import fetch_yahoo_series

series = fetch_yahoo_series(["TSLA", "NVDA"], period="1y", interval="1d")

fragment = render_html(
    series,
    ratio=(16, 9),
    period_label="1 year",
    mode="indexed",
    html_fragment=True,
    title="TSLA vs NVDA — indexed to 100",
    tz="America/New_York",
    theme="light",
)

page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TSLA vs NVDA</title>
</head>
<body>
  <h1>TSLA vs NVDA</h1>
  <section style="max-width:1000px">{fragment}</section>
</body>
</html>
"""
Path("tsla-nvda-indexed.html").write_text(page, encoding="utf-8")
```

Each series starts at 100 using its own first returned observation. A value of 120
means a 20% gain from that baseline. The renderer does not automatically align the
first observation across series; choose a common starting date when that matters.
For TSLA alone in absolute prices, fetch `["TSLA"]`, use `mode="absolute"`, and set
`value_unit="USD"` and a suitable title.

## Rendering options

Arguments and keyword options for `render_html`:

| Option | Meaning |
| --- | --- |
| `html_fragment=False` | Full HTML document by default; `True` returns embeddable markup and scripts |
| `ratio` (required) | `(width, height)` aspect-ratio tuple; passed as the second argument or by keyword |
| `fit=False` | `True` sizes the chart to 90% of the viewport height |
| `pixel_size=None` | Optional `(width, height)` pair of explicit CSS pixel dimensions; overrides responsive sizing |
| `mode="absolute"` | `absolute`, `indexed`, `log`, `drawdown`, `returns`, `relative`, `cumulative`, `delta`, `seasonal`, `ridge`, `aligned`, or `rank` |
| `theme="auto"` | `light`, `dark`, or the browser's color preference when loaded |
| `baseline="start"` | With `mode="indexed"`, choose `"start"`, `"end"` or a date such as `"2026-01-06"` |
| `tz="UTC"` | `UTC`, `local`, or an IANA zone such as `America/New_York` |
| `value_unit="USD"` | Unit label for values; percentage modes and relative mode supply their own unit |
| `interval_label="Daily"` | Sampling description used for returns/delta titles |
| `title=None` | Custom title; otherwise generated from mode and period |
| `show_legend=True` | Whether to show the legend |
| `line_style="linear"` | `linear`, `step-pre`, `step-post`, or `step-mid` |
| `color_cycle="tab10"` | `tab10`, `Set1`, `Set2`, `Dark2`, `Accent`, `Pastel1`, or `tab20` |
| `xlim=None` | Optional `(start_datetime, end_datetime)` initial time bounds |
| `cycle=None`, `cycle_count=None` | Seasonal overlay metadata; ridge uses `cycle` to group original observations (default `year`) |
| `ridge_values="raw"` | Ridge observations: `raw`, `returns`, or `delta` |
| `ridge_layout="stacked"` | Ridge rows: `stacked` per series-period pair, or `overlay` per period |

`ratio` is an explicit function argument, not an option with a default. Values in
the table describe the other defaults. `--ratio fit` on the CLI maps to `fit=True`.

`--ratio fill` (`fill=True` in Python) makes the chart cover the whole viewport,
for example when a page is shown full screen in a web view. A full document gets
`margin:0`, `height:100%`, `overflow:hidden` and a page background matching the
theme (`#111` for dark, white for light; `auto` follows the system preference)
with a `100vh` chart, so no margin or strip remains. With `--html-fragment` the
chart fills its container (`height:100%;width:100%`), so the parent element needs
a definite height; no `<style>` element or global rule is emitted. `fill` is
accepted only with `--backend plotly`, and not with `--controls`, `--serve`,
`--width`/`--height` or `pixel_size`.

Width is responsive. A fragment's height follows its containing element's width
according to `ratio`, with a minimum of 240 pixels. Full-page output uses viewport
width for the ratio, a 320-pixel minimum, and an 85%-of-viewport-height preferred
cap. `fit=True` takes precedence unless `pixel_size` is set. Use
`pixel_size=(1920, 1080)` in Python or `--width 1920 --height 1080` on the CLI for
explicit dimensions. If one CLI dimension is omitted, the other is inferred from
`--ratio` (4:1 by default). Arbitrary background colors and transparency are not
exposed; use the light/dark themes for supported backgrounds.

With `tz="local"`, the generating machine's IANA zone is stored in the chart so
viewing it elsewhere does not change its interpretation. Tick labels adapt to
zoom and available width. Full hover timestamps retain the timezone and offset.

## Data preparation: gaps and seasonal cycles

The CLI prepares observations before rendering. Direct Python callers must do the
same preparation when needed; `render_html` does not accept a `gaps` option.

For missing timestamps, call `termseries.timeseries.gaps.apply_gaps(series, "show")` before
rendering. It returns series with NaN sentinels that break lines. `"connect"` skips
detection. A duration such as `"1h"` additionally requires the interval to exceed
that duration, while retaining the normal cadence-based detection rule.

Gap detection requires at least three observations. It detects intervals exceeding
1.5 times the median positive interval; duplicates do not contribute to that
median. Both comparisons are strict. Missing mathematical results remain gaps even
with `"connect"`. No policy fills with zero or removes time from the axis.

For seasonal mode, use `termseries.chart.modes.seasonal.count_cycles` and `wrap_series` on the
prepared input before rendering. Supply the same display timezone (resolved with
`termseries.timeseries.periods.resolve_tz`) to both helpers, then pass the wrapped data with
`mode="seasonal"`, `cycle="year"` (or `"quarter"` / a duration), and `cycle_count`.
Do not pass unwrapped observations and expect the renderer to split them into cycles.
Seasonal hover shows projected cycle positions rather than original timestamps.

Numerical transformations for indexed, drawdown, returns, cumulative and delta
modes run inside the renderer; do not pre-transform the data a second time. Relative
mode uses the last observation per display-timezone calendar date, joined on common
dates, rather than an intraday timestamp join. Existing gap insertion precedes value
transformations, so a sentinel can also suppress adjacent returns/deltas.

## Embedding and sharing

Insert a fragment into the page body through a rendered HTML template or server-side
include. Each fragment has a unique chart ID. Its scripts must execute: assigning
the string to `innerHTML` alone does not initialize the chart. A template engine
must treat this generated markup as HTML rather than escaping the entire fragment.

Fragments include Plotly.js and the observations. Multiple fragments currently
repeat the library payload. The comparison gallery demonstrates loading it once
when building a page directly from figures; that is separate from the fragment CLI.

A full-page export can instead be embedded using an iframe:

```html
<iframe src="stocks.html" title="TSLA vs NVDA"
        style="width:100%;height:450px;border:0"></iframe>
```

Serve the chart file at a path the host page can access. An iframe keeps the chart's
styles and scripts separate. Neither method publishes the chart or starts a server.

See the [offline comparison gallery](examples/browser-examples.html) for actual
Matplotlib PNGs beside interactive Plotly charts, and the
[validation report](validation.md) for measured performance and
compatibility checks. Large datasets can produce files tens of megabytes in size;
there is no application-level downsampling or point cap.

For ridge mode, pass original timestamped observations directly to `build_figure`
or `render_html`; the renderer groups them into periods. Do not call
`wrap_series` first. For example:

```python
fig = build_figure(
    data, (4, 2), "2y", mode="ridge", cycle="quarter",
    ridge_values="returns", ridge_layout="overlay",
)
```

See [Ridge distributions](modes.md#ridge-distributions) for normalization and
missing-value behavior.

For event alignment, pass original timestamped observations and optionally a
mapping of exact series names to timezone-aware event datetimes:

```python
fig = build_figure(data, (4, 2), "5y", mode="aligned", aligned_values="indexed")
# Explicit events: add align={"TSLA": datetime(...), "NVDA": datetime(...)}.
```

Omitting `align` starts each series at its first finite observation. Use
`aligned_values="raw"` to retain original units. The renderer selects elapsed-time axis units automatically (seconds through
years; months and years use fixed Gregorian average lengths); do not apply seasonal wrapping first.

Use `mode="rank"` with original timestamped series for rank comparisons. The
renderer computes cross-series ranks, honors `line_style` for sloped or stepped connections, and uses
alternating colors on shared segments for ties. Hover reports integer ranks rather than display styling. See [Rank comparisons](modes.md#rank-comparisons).

For rank mode, `rank_ties="curved"` fans shared connections into parallel curves
that meet at observation points. The default `rank_ties="dashed"` alternates colors.

Rank charts accept `rank_one="top"` (default) or `rank_one="bottom"` to select
the position of rank 1 without changing computed ranks.

## Offline control bar

See [Browser controls and data lifecycle](browser-controls.md) for the complete
button reference, the visible-versus-included rank example, and snapshot/cache
behavior.


```sh
termseries --backend plotly --controls --output viewer.html --open yahoo TSLA NVDA --last 2y
```

`--controls` exports a standalone viewer with a compact menu above the chart.
Plotly and the prepared chart views are embedded, so the file works offline and
can be shared without a server. Ordinary chart-only exports remain the default.
Controls require a full HTML document and cannot be combined with `--html-fragment`.

The menu offers a color palette, legend-based visibility, every chart
mode, line style, theme, legend visibility, and a
visible-range selector (all loaded data, last half, or last quarter). Relevant
controls appear for each mode:

| Mode | Controls |
| --- | --- |
| Seasonal | Cycle |
| Ridge | Cycle, raw/returns/delta values, stacked/overlay layout |
| Aligned | Raw/indexed values |
| Rank | Dashed/curved ties, rank 1 at top/bottom, sloped/stepped lines |

Cycle choices are `year`, `quarter`, `1w`, `90d`, plus the initial `--cycle` if
different. Event timestamps are fixed by `--align` at export; without it,
alignment uses each series' first finite observation. Reset controls restores
the exported defaults. Click legend entries to hide individual traces; Plotly's
standard tools provide pan, zoom, reset axes, and PNG download.

Visible range only zooms the prepared view. It does not fetch history, filter
observations before transformations, or recompute indexing baselines and ridge
densities. Ridge range selection is disabled because its x-axis represents values.
Symbols, source, sampling interval, arbitrary cycles, and event timestamps cannot
be changed after export. Unsupported views show an explanation and remain
recoverable by choosing another mode (for example, relative mode needs two series).

Exports prepare numerical configurations through the same Python renderers used
for chart-only output. This avoids differences in rank, density, and seasonal
calculations, but increases generation time and file size. It is best suited to
moderate datasets. For large datasets, prefer chart-only HTML. The viewer uses a
responsive viewport layout rather than the chart-only aspect-ratio/pixel sizing.

Python callers pass **original timestamped data**, including for seasonal mode:

```python
html = render_html(data, (4, 2), "2y", controls=True, mode="seasonal", cycle="quarter")
```

Do not call `wrap_series` before a controls export: the viewer prepares seasonal
views internally so other modes retain their original timelines.

Click legend entries to hide traces without removing series from calculations.
Offline exports cannot change the calculation population. **Colors** provides the same categorical palettes as the
CLI/TUI (`tab10`, `Set1`, `Set2`, `Dark2`, `Accent`, `Pastel1`, `tab20`). Ridge series retain their chosen color across periods. Seasonal mode instead
assigns a distinct palette color to each source-season curve, matching terminal
and TUI output. Palettes repeat when there are more curves than colors.

## Local viewer with editable source inputs

```sh
termseries --backend plotly --serve --open yahoo MSFT AAPL --last 2y
```

`--serve` starts a local server on `127.0.0.1` by default using a free port and enables the
control bar. For Yahoo, enter symbols in **Yahoo tickers**, separated by commas or spaces,
then press Enter in the source field to load them. Loading reuses a retained snapshot when available, or fetches data through the
source adapter otherwise. **Refresh data** always fetches fresh observations.
The original period, interval, and range settings are retained.
Keep the CLI running; Ctrl-C stops it. `--open` opens the printed URL.

Live mode supports every source subcommand, with up to 20 source inputs per request.
Chart controls persist across ticker reloads through the URL, including mode,
palette, theme, cycle, line style, legend, range, and mode-specific settings. Explicit alignment
events revert to automatic origins when the symbol list changes. Failed input reloads and refreshes keep the previous chart and controls visible,
show an inline error, and allow correction/retry or **Keep current inputs**. Live pages
need the local server to load different symbols; ordinary `--controls` exports
remain portable and offline, with legend-based visibility only. `--output` does
not write a file in server mode.

### Live calculation controls and stable URLs

Use `--host ADDRESS` to change the bind address (see the
[network access and authentication caveat](browser-controls.md#access-from-another-device)).
Use `--port 8765` with `--serve` for a stable local URL. The default (or `--port 0`)
selects a free port. A port already in use produces an error; the viewer never
stops another process to claim it.

Live mode separates three actions:

- **Source inputs + Enter** fetches a different input set and preserves
  compatible controls. Explicit alignment events reset when symbols change.
- **Include in calculations** recomputes the chart from selected loaded series.
  Rank populations and relative comparisons change accordingly. Rank still needs
  at least two series, and relative mode exactly two; invalid selections show an
  error that can be corrected without a reload.
- **Legend entries** hide traces without recomputing calculations. In seasonal
  mode, each legend entry controls one source-season curve. There is no separate
  visibility field.

Server mode prepares one requested numerical view at a time, rather than all
possible views. Live views are pinned to an immutable data snapshot. The server retains up to
eight snapshots; **Refresh data** fetches a new snapshot and replaces all prepared
views together. Other open pages retain their previous snapshot until it is
evicted; an expired snapshot requires an explicit refresh. Changing calculation inputs reuses the pinned data; changing presentation controls reuses the current prepared view.
Offline exports still embed their selectable views for portability.

### Source input syntax

The source is fixed by the launch subcommand; reloads retain its period, interval,
resampling, aggregation, credentials, and unit settings. Credentials stay in the
Python process and are not embedded in the viewer. Plot modes and calculation
selection operate on the resulting series, which may differ from source inputs.

| Source | Editable inputs |
| --- | --- |
| Yahoo | Tickers, separated by commas or spaces |
| CSV | File paths with optional `:column1,column2` selectors |
| Home Assistant | Entity IDs such as `sensor.temperature` |
| Polymarket | The same market/token identifiers accepted by its CLI |
| Obsidian | Daily-note directories with `:field1,field2` selectors |

For non-Yahoo sources, separate inputs with spaces and quote paths containing
spaces, just as in the shell. Commas in column or field selectors are preserved;
inputs are never uppercased. For example, the CSV field can contain:

```text
'/Users/me/My Readings.csv:temp,humidity' other.csv:power
```

Launch examples:

```sh
termseries --backend plotly --serve --port 8765 --open csv 'My Readings.csv' --last max
termseries --backend plotly --serve --open obsidian 'My Vault/Daily:mood,weight'
termseries --backend plotly --serve --open hass sensor.temperature --last 7d
termseries --backend plotly --serve --open polymarket market-slug --last 1mo
```

CSV and Obsidian inputs can each produce several chart series. Reload requests
retain the original file/directory selectors; **Include in calculations** selects
among the expanded output series. Reading a file or directory that does not exist shows an inline error while
retaining the previous chart. Use **Refresh data** to read changed file contents;
there is no automatic expiry that could mix data across chart modes.

### Refresh and Home Assistant units

Pressing Enter in the source field selects a source input set, reusing its retained snapshot when
available. **Refresh data** always fetches fresh observations for the currently
loaded inputs, re-detects Home Assistant units, and discards prepared browser
views atomically after success. Failure leaves the old snapshot, chart, and
controls intact. Presentation and compatible selection settings are preserved.

Without an explicit `hass --unit`, each loaded sensor's unit is detected for the
snapshot. Changing from a temperature sensor to a power sensor updates the axis
label accordingly. Incompatible units in one load produce an explicit error
rather than reusing the first sensor's label. Use matching sensors, or launch
with an explicit `--unit` when an intentional shared label is appropriate; this
option labels values and does **not** convert them.

The toolbar keeps primary actions compact. Open **Chart settings** for colors and presentation, or **Mode settings** for
calculation inputs and options relevant to the selected mode and source. Panels
overlay the chart and close with Escape.

**Chart settings → Legend clicks** selects individual-curve or whole-source
visibility. Whole series groups seasonal/ridge curves by source and adds group
titles. Rank marker/line components and ridge fill components always toggle
together. Changing grouping shows all curves again; calculations are unchanged.

Shift-click a legend curve to toggle every curve from its source, independently
of the Legend clicks setting. Any visible curves cause the whole source to hide;
when all are hidden, Shift-click shows them all. Calculation inputs are unchanged.
