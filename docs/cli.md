# CLI reference


```sh
termseries [GLOBAL OPTIONS] SOURCE [SOURCE OPTIONS] [ITEMS...]
termseries --help
termseries yahoo --help
termseries csv --help
```

For machine-readable reports, see [Automation](automation.md).

## Chart panes

Use `termseries --output pane` with a chart source for a tiled split in Rex,
HERDR or iTerm2. Use `termseries --floating` in Rex for a floating window.
Run `termseries pane toggle` from the same Rex block to hide or restore its
latest open floating chart. See [pane examples](output.md#reusable-chart-panes).

For automation, `termseries capabilities --json` lists supported split hosts
in `panes` and floating hosts in `floating_panes`. These lists describe
support in the installed version. They do not probe the current terminal.

## Shared options

| Option | Description |
|---|---|
| `--dry-run` | Validate a source request and print a JSON preview without fetching data |
| `--quiet`, `-q` | Suppress progress and success messages |
| `--metadata PATH` | Write one-shot chart metadata to a separate JSON file |
| `--error-format` | Report errors as `text` (default) or `json` on stderr |
| `--backend` | `matplotlib` (default) for terminal/PNG, or optional `plotly` for browser HTML |
| `--html-fragment` | Export embeddable markup and scripts; requires `--backend plotly` |
| `--open` | Open the saved browser chart; requires file output and `--backend plotly` |
| `--ratio W:H` | Figure aspect ratio (default: 4:1); `fit` fills the terminal or uses viewport height for browser output; `fill` makes a Plotly page cover the whole viewport (requires `--backend plotly`; see [Browser Output](browser.md)) |
| `--width PX` / `--height PX` | One-shot PNG/HTML output size in pixels; unavailable with `--interactive`. Specify either dimension to infer the other from `--ratio` (default: 4:1), or both for an exact size. |
| `--theme` | `light`, `dark`, or `auto` (terminal detection for PNG; browser preference for HTML) |
| `--split` | Position new splits below (default), right, above or left |
| `--pane-size` | New split percentage, 1–99 (default 50). iTerm2 supports below or right at 50% |
| `--floating` | [Float a chart in Rex](output.md#floating-charts-in-rex). Implies pane output and defaults to fit |
| `--new-pane` / `--reuse-pane` | Open another window or reuse the original split or latest floating chart |
| `--pane` | Select `auto`, `rex`, `herdr` or `iterm2` for `--output pane` or [`show chart.png`](output.md#reusable-chart-panes) |
| `--output` | `auto`, `inline` or `pane` (PNG only), `-` (stdout), or a file path. Paths ending in `.csv` or `.json` receive [data](output.md#data-files) |
| `--format` | Write the data as `csv` or `json` instead of a chart, to stdout unless `--output` names a file (see [Data files](output.md#data-files)) |
| `--mode` | Chart mode: absolute, indexed, log, drawdown, returns, relative, cumulative, delta, seasonal, ridge, aligned, rank |
| `--baseline` | With `--mode indexed`, set 100 at `start` (default), `end` or the first finite observation on or after `YYYY-MM-DD` in `--tz`. See [Choosing a chart mode](choosing-a-mode.md). |
| `--cycle` | Seasonal cycle length: `year`, `quarter`, or a duration (e.g. `1w`, `90d`) — valid with `--mode seasonal` or `--mode ridge`, defaults to `year` (see [Seasonal Mode](seasonal.md)) |
| `--right SERIES` | Draw a series against a second y-axis on the right; repeat for more. Valid with `--mode` absolute, log, cumulative or delta, for one-shot charts (see [Two y-axes](modes.md#two-y-axes)) |
| `--axes auto\|single` | `auto` (default) gives series in exactly two units a y-axis each; Home Assistant only. `single` keeps one axis, as does `--right` when you choose the series yourself |
| `--right-unit TEXT` | Unit label of the right y-axis (default: the source's unit); requires `--right` |
| `--title` | Custom chart title (default: auto-generated from mode/period/series) |
| `--legend` / `--no-legend` | Show or hide the series legend (default: shown) |
| `--legend-loc` | Where the legend goes: `auto` (default, where it covers the least data), `below` the plot, or inside it at `upper-left`, `upper-right`, `center-left`, `center-right`, `lower-left` or `lower-right`. `top`, `middle` and `bottom` keep to the legend's own side. Not for rank, aligned or ridge, nor with `--controls` or `--serve`. |
| `--right-legend-loc` | The same for the legend of the right y-axis; requires `--right`. It cannot name the same corner as `--legend-loc`, and `below` applies to both legends |
| `--tz TZ` | Timezone for x-axis: `UTC` (default), `local`, or IANA name (e.g. `Europe/Berlin`) |
| `--colors` | Matplotlib color cycle: tab10, Set1, Set2, Dark2, Accent, Pastel1, tab20 |
| `--gaps` | Gap handling: `connect` (default), `show` (break lines at gaps), or duration threshold (e.g. `1h`) |
| `--line-style` | Line connection style: linear (default), step-pre, step-post, step-mid |
| `--style PATH` | Extra `.mplstyle` file layered on top of the base theme (see [Custom Styles](styles.md)) |
| `-c` / `--copy` | Copy plot to system clipboard |
| `-i` / `--interactive` | Launch Textual TUI |
| `--reload DURATION` | Auto-reload for `-i` or Plotly `--serve`: integer seconds or an integer with `s`, `m`, `h`, `d`; `0` disables it; Yahoo and Polymarket need at least `30s`. Browser maximum `2147483s` |
| `--watch` | Keep the `-i` chart current in the way that suits the source: polling, or redrawing a CSV when it changes. See [Keep the chart current](tui.md#keep-the-chart-current) |
| `--protocol` | PNG inline protocol: `auto`, `kitty`, `iterm2`, or `sixel` |
| `--version` | Print the installed version and exit |

Home Assistant charts also accept `hass --statistics hour|day|week|month`, which
plots long-term statistics for periods older than the recorder's raw history,
and `--statistics-type mean|min|max|state|sum` (default `mean`) for the value of
each bucket. Both need `pip install 'termseries[hass]'`; see
[long-term statistics](sources/hass.md#older-data-long-term-statistics).

Yahoo intraday charts also accept `yahoo --extended-hours` and
`yahoo --time-axis trading`; see [extended hours and trading time](sources/yahoo.md#extended-hours).
US-market CSV files accept `csv --time-axis trading --market us`; see
[trading time for CSV](sources/csv.md#trading-time-for-us-market-series).

Source references: [Yahoo](sources/yahoo.md), [Polymarket](sources/polymarket.md),
[CSV](sources/csv.md), [Home Assistant](sources/hass.md), and
[Obsidian](sources/obsidian.md). See [Time ranges](time-ranges.md) for the shared
range syntax, [Output](output.md) for dispatch, and [Browser charts](browser.md)
for backend-specific restrictions.

Ridge options: `--ridge-values raw|returns|delta` (default `raw`) and
`--ridge-layout stacked|overlay` (default `stacked`). See [Chart modes](modes.md).

Aligned options: repeat `--align SERIES=TIMESTAMP` for explicit events, or omit
it to start each series at its first finite observation. `--aligned-values
raw|indexed` defaults to `indexed`. See [Event-aligned comparisons](modes.md#event-aligned-comparisons).

`--mode rank` compares highest-first ranks using sloped or stepped lines and alternating colors
for ties. See [Rank comparisons](modes.md#rank-comparisons).

`--rank-ties dashed|curved` selects alternating colors or closely spaced curved
connections for ties (default `dashed`); requires `--mode rank`.

`--rank-one top|bottom` places rank 1 at the top (default) or bottom of the
chart. It changes only axis orientation, preserving rankings and tie handling.
Requires `--mode rank`.

`--controls` adds an offline menu to `--backend plotly` output. Requires a full
HTML document; see [Offline control bar](browser.md#offline-control-bar).

`--serve` enables a local viewer with editable source inputs and implies
`--controls`. Requires `--backend plotly`; keep the command running and use
Enter in the source field to load different inputs.

`--port NUMBER` fixes the local viewer port (requires `--serve`); omit it or use
`0` for a free port. Live viewers preserve controls across ticker changes and
provide separate visibility and calculation-selection controls.

`--host ADDRESS` selects the viewer bind address (requires `--serve`; default:
`127.0.0.1`). Use `0.0.0.0` for network access only on a trusted network: the
viewer has no authentication and can fetch data or access local sources. See
[network access](browser-controls.md#access-from-another-device).
