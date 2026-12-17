# Browser controls: data, selections, and refresh

The viewer distinguishes **what data is loaded**, **which series participate in
calculations**, and **which results are visible**. These choices are independent.

## Start a viewer

```sh
termseries --backend plotly --serve --port 8765 --open yahoo MSFT AAPL --last 2y
```

Keep the command running while using the local viewer. All five source
subcommands support `--serve`. The source, period, interval, resampling,
aggregation, and unit overrides are chosen at launch. See the
[browser guide](browser.md#source-input-syntax) for source input syntax.

For a portable offline file instead:

```sh
termseries --backend plotly --controls --output viewer.html yahoo MSFT AAPL --last 2y
```

An offline file has the data and selectable views prepared at export. It cannot
fetch new inputs, refresh data, or change the calculation population.

## Compact toolbar

The main row keeps source inputs, Refresh, and Mode visible, with two menus:

| Menu | Controls |
| --- | --- |
| **Chart settings** | Colors, line style, theme, legend visibility/click behavior, visible range, and reset |
| **Mode options** | Calculation inputs and only the selected mode's options: seasonal/ridge cycles, ridge values/layout, aligned values, or rank ties/orientation |

Mode options identifies the selected mode and source (Yahoo price series, CSV
columns, Home Assistant sensors, Polymarket series, or Obsidian fields). Modes
work across all sources; source input syntax and launch settings remain specific
to the subcommand. Offline exports keep calculation inputs fixed.

Choose **Indexed (start)** or **Indexed (end)** in the mode menu. Launch with
`--mode indexed --baseline 2026-01-06` to add that date as a third choice.
See [Choosing a chart mode](choosing-a-mode.md) for the calculation.

The panels overlay the chart instead of permanently consuming chart space.
Opening one closes the other. Press Escape or click outside to close a panel.
Offline exports omit the source-loading controls.

Click Plotly legend entries to hide lines; there is no separate visibility field.

## Tooltips

Hover a control or its label, or focus the control with the keyboard, to read its
explanation. Press Escape to dismiss the tooltip. Each control also has a
screen-reader description. The tooltips distinguish source fetches, calculations,
and visibility, including the rank example below.

## What each control does

| Control | Effect | Fetches source data? |
| --- | --- | --- |
| **Source inputs + Enter** | Selects an input set and loads its retained snapshot, or fetches one if unavailable. Compatible controls and calculation selections are preserved. | Only if no retained snapshot exists |
| **Refresh data** | Fetches fresh observations for the currently loaded inputs and replaces prepared views together after success. | Always |
| **Include in calculations** | Recomputes the selected mode using only the selected loaded series. | No |
| **Legend clicks** | Choose **Individual curve** (default) or **Whole series**. Whole series toggles every seasonal or ridge curve from the same source. Changing the setting shows all curves again. | No |
| **Legend entries** | Hide/show the curve or source group according to Legend clicks. Rank markers/lines and ridge fills always stay together. | No |
| **Visible range** | Zooms all loaded data, the last half, or the last quarter. It does not filter observations before calculations. | No |
| **Mode and mode-specific controls** | Prepare a view from the same snapshot, including ranks, densities, or indexed values. | No |
| **Colors, theme, line style, legend** | Change presentation. Rank line style can require new connection geometry from the same snapshot. | No |
| **Reset controls** | Restores launch defaults, selects all loaded calculation inputs, and resets visibility and range. | No |
| **Keep current inputs** | After a failed load, restores the input field to the currently loaded inputs and clears the error. | No |

The calculation selector supports multiple selections; use Ctrl/Cmd-click to
select or deselect entries. Changes take effect immediately. Rank mode requires
at least two included series; relative mode requires exactly two. Errors leave
the controls available for correction.

Changing the source-input text alone does not load anything. Press Enter in the
source field to apply it. **Refresh data** refreshes the inputs already loaded,
not unsubmitted edits in that field.

## Shift-click shortcut

**Shift-click any legend curve** to toggle every curve from its source series,
regardless of the Legend clicks dropdown. If any curve from that source is visible,
Shift-click hides them all; if all are hidden, it shows them all. Other sources
and calculation inputs are unchanged. This includes the fill/baseline components
of ridge plots and the marker/line components of rank plots.

Ordinary clicks keep the chosen individual-curve/whole-series behavior. The
dropdown remains available for touch use without a Shift key.

## Visible versus included: a rank example

Suppose the values are A = 30, B = 20, and C = 10:

| Selection | Calculation population | Visible ranks |
| --- | --- | --- |
| All included and visible | A, B, C | A = 1, B = 2, C = 3 |
| B hidden using the legend | A, B, C | A = 1, C = 3 |
| B excluded from calculations | A, C | A = 1, C = 2 |

Hiding a competitor does not remove it from ranking. Excluding it does.
Similarly, a relative comparison uses its two included series even if a result
is hidden. Visibility controls do not recalculate ratios, densities, or baselines.

## Source inputs versus chart series

Inputs identify what the source should read: tickers, sensor IDs, market/token
identifiers, file paths, or directory/field selectors. Chart series are the
results returned by those inputs.

For example, this single CSV input produces two chart series:

```text
'My Readings.csv:temp,humidity'
```

Use the source-input field to change the file or columns. Use **Include in
calculations** to choose among the resulting temperature and humidity series.
Changing that selection does not reread the file.

## Snapshots and the two caches

A **snapshot** is a retained set of fetched observations and associated sensor
units. Each live page pins its numerical views to one snapshot, so changing modes
cannot silently mix older and newer observations. Snapshots do not expire on a
timer and do not update automatically.

There are two caches:

1. **Server snapshots:** the local Python process retains up to eight snapshots.
   Loading a retained input set can reuse its snapshot. When capacity is reached,
   the oldest snapshot is evicted. A page requesting a new view from an evicted
   snapshot gets an explicit instruction to refresh instead of silently fetching
   newer data.
2. **Prepared browser views:** the page caches numerical configurations already
   requested from its snapshot. Switching back to a prepared configuration reuses
   it. New calculation selections are prepared from the same snapshot.

**Refresh data** fetches a new snapshot and replaces the page's prepared views
together. Until it succeeds, the previous chart, data, and controls remain in
place. Refreshing one page does not silently update other open pages. Restarting
the server clears its retained snapshots.

Use **Refresh data** to see new market observations, updated sensor history, or
changed CSV/Obsidian files. Switching mode, changing visibility, or clicking
**Reset controls** does not refresh data.

## Failures and sensor units

Failed source loads or refreshes show an inline error while retaining the previous
chart and controls. Correct the inputs and retry, or choose **Keep current
inputs**. A failed calculation also leaves the previous chart visible; the error
and status identify that it has not been updated to the requested settings.

Home Assistant sensor units are detected for each snapshot unless `--unit` was
explicitly supplied. Changing sensors or refreshing updates detected units.
Incompatible units produce an error rather than retaining an incorrect axis
label. An explicit `--unit` overrides the label; it does not convert values.

**Legend clicks** lives in Chart settings; **Include in calculations** lives in Mode options. Whole-series groups have source titles
in the legend; individual curves retain their own colors. Grouping changes only
visibility and never removes series from calculations. The choice persists across
source reloads and refreshes, and Reset controls restores Individual curve.

## Scheduled reloads

Use `--reload 1m` with `--backend plotly --serve` to fetch fresh data periodically:

```sh
termseries --backend plotly --serve --open --reload 1m yahoo AAPL
```

Values are positive integer seconds (`30`) or integers with lowercase `s`, `m`,
`h`, or `d` suffixes. `0` disables scheduled reloads. Fractions, compound durations,
spaces, and calendar units are rejected. Standalone HTML cannot reload sources.
Yahoo and Polymarket are public APIs that limit how often clients may ask, so
their shortest interval is `30s`, at launch and in the viewer. CSV, Home
Assistant and Obsidian accept any positive interval.

The toolbar shows **Updated** with the time the displayed data was fetched, in
the browser's local time. A failed reload leaves that time unchanged.

Scheduled reloads use the same action as **Refresh data**, preserving applied
controls and ignoring unsubmitted source-input edits. Requests do not overlap;
failures retain the previous chart and retry on the next interval. Use
**Chart settings → Auto-reload interval** to edit the duration and press Enter
to apply it. Browser timers accept at most 2,147,483 seconds (just under 25 days).
Longer intervals in saved URLs are ignored. Invalid values show an inline error. **Pause auto-reload** /
**Resume auto-reload** controls the timer. The toolbar shows the current status.
The interval and paused state survive refreshes and source loads. Set the
interval to `0` to disable it; these controls are available even without a
launch-time `--reload` value.

## Access from another device

The server binds to `127.0.0.1` by default. Use `--host` to choose another bind
address, for example to access charts from your network or a container:

```sh
termseries --backend plotly --serve --host 0.0.0.0 --port 8765 \
  --reload 1m yahoo BTC-USD
```

Open `http://<server-ip>:8765` on the other device. `0.0.0.0` is the bind address,
not the address to open; `--open` uses localhost when binding to `0.0.0.0`.

The viewer has no authentication. Its source controls can trigger data fetches
or access local sources. Binding beyond localhost should be an explicit choice
for a trusted network; do not expose this server directly to the public internet.

## Appearance shortcut

The top navigation bar's **Auto / Dark / Light** button cycles through system
appearance, dark mode, and light mode. It updates both the page and chart. Auto follows your
system's appearance. Served refreshes preserve the selected theme.

When all calculation inputs are selected, loading additional source inputs
also includes their series in the plot. A deliberately selected calculation
subset is preserved when it remains compatible with the loaded inputs.

The browser viewer carries a **Beta** badge: its controls and layout may change.

Manual and scheduled data refreshes preserve manually zoomed or panned axis
ranges. The visible time window stays fixed while new observations load. Plots
without a manual zoom continue to use their normal data bounds. Reset controls,
loading source inputs, changing the visible-range preset, or changing calculation
settings clears the saved zoom.

Refresh now uses a circular-arrow icon in the toolbar. Auto-reload uses a
clock-and-arrow icon beside its interval in Chart settings, accented when active.
Hover or focus either icon for its description. Refresh spins while fetching
(unless reduced motion is enabled).

## Source observation cache

The live server keeps a bounded in-memory cache of source observations in addition
to its immutable viewer snapshots. Reordering ticker inputs reuses observations;
adding tickers fetches only missing tickers. Expanded sources such as CSV selectors
retain request-level identity. New selections may combine retained observations
with newly fetched inputs; use Refresh data to fetch the full applied set together.
Manual and scheduled refreshes bypass observation reuse and still fetch the full
requested history. Cached observations have no automatic freshness expiry and
are discarded when the server stops. Existing browser snapshots remain unchanged
until explicitly refreshed. Standalone HTML performs no source fetching.
