# termseries

[![CI](https://github.com/deeplook/termseries/actions/workflows/ci.yml/badge.svg)](https://github.com/deeplook/termseries/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/termseries.svg)](https://pypi.org/project/termseries/)
[![Python](https://img.shields.io/pypi/pyversions/termseries.svg)](https://pypi.org/project/termseries/)
[![Downloads](https://img.shields.io/pypi/dm/termseries.svg)](https://pepy.tech/project/termseries)
[![License](https://img.shields.io/github/license/deeplook/termseries.svg)](https://github.com/deeplook/termseries/blob/main/LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=flat&logo=buy-me-a-coffee&logoColor=black)](https://www.buymeacoffee.com/deeplook)

**Explore time series from the command line.** Plot a CSV file, compare trends,
spot seasonal patterns and export interactive charts that work offline.
Connect directly to Yahoo Finance, Polymarket, Home Assistant or Obsidian.

**[Documentation](https://deeplook.github.io/termseries/)** ·
[Examples](https://deeplook.github.io/termseries/examples/) ·
[Python and embedding](https://deeplook.github.io/termseries/browser/) ·
[Changelog](CHANGELOG.md)

![termseries output in Rex](images/termseries-rex.png)

<details>
<summary>Compare series from a common baseline</summary>

[![Series rebased to 100](images/indexed.png)](docs/modes.md)

</details>

<details>
<summary>Overlay seasonal cycles</summary>

[![Cycles overlaid on a shared axis](images/seasonal.png)](docs/seasonal.md)

</details>

<details>
<summary>Explore the interactive terminal controls</summary>

[![Interactive terminal controls](docs/assets/termseries-tui.png)](docs/tui.md)

</details>

## Install

```sh
pip install termseries
# Optional browser charts:
pip install 'termseries[browser]'
```

Or use uv: `uv tool install termseries`. Python 3.10 or newer is required.

## Quick start

Download [sensors.csv](docs/assets/sensors.csv) and run this from its directory
for an offline first chart.

```sh
termseries csv sensors.csv --last auto
```

```sh
# Terminal plot or PNG fallback:
termseries yahoo TSLA AAPL

# Compare daily closing prices, rebased to 100:
termseries --mode indexed yahoo --last 1y TSLA NVDA

# CSV data, fitted to its actual time span:
termseries csv readings.csv --last auto --unit °C

# Interactive terminal UI:
termseries -i yahoo TSLA NVDA

# Standalone, offline browser chart:
termseries --backend plotly --mode indexed --ratio 16:9 --theme light \
  --output stocks.html --open yahoo --last 1y TSLA NVDA
```

To keep the chart beside your shell or coding agent, use a
[reusable Rex, HERDR or iTerm2 pane](docs/output.md#reusable-chart-panes).

```sh
termseries --output pane --mode indexed yahoo --last 6mo AAPL MSFT TSLA
termseries --new-pane --split right show chart.png
termseries --backend plotly --controls --output pane yahoo AAPL  # needs terminal-browser
```

[terminal-browser](https://github.com/zenbu-labs/terminal-browser) is an
optional, separate program that shows web pages in a terminal pane. Read
[the notes](docs/output.md#interactive-charts-in-a-pane) before installing it.

In Rex, [float charts](docs/output.md#floating-charts-in-rex) without
moving tiled panes. Use **⌥⌘M** on macOS to hide or restore a window.
No plugin or custom shortcut is required. In HERDR and iTerm2, use the
split commands above.

```sh
termseries --floating --mode indexed yahoo --last 6mo AAPL MSFT TSLA
termseries --floating --new-pane yahoo AAPL
termseries pane toggle
```

One-shot terminal plots default to a 4:1 aspect ratio. Use
`termseries --ratio fit yahoo AAPL` to size the plot to the terminal window,
leaving one row for the shell prompt. The interactive TUI (`-i`) defaults to `fit`.

Chart dimensions can be selected explicitly with `--width` and `--height`:

```sh
termseries --width 1920 --height 1080 --output chart.png yahoo TSLA AAPL MSFT
```

Global options go before the source command; source-specific options go after it.
Use `termseries --help` or `termseries SOURCE --help` for the CLI reference.

### Saved preferences

Run `termseries config` to see which settings come from flags, a file or
built-in defaults. Save preferences in `.termseries.env` in your working
directory or `~/.config/termseries/termseries.env`. The first file found wins.

```sh
termseries --no-config config
termseries --config ./presentation.env yahoo TSLA
```

See [Configuration](docs/configuration.md) for the nine supported settings
and a Kitty example.

### Use with coding agents

MCP clients can use the `fetch`, `plot` and `compare` tools of
[`termseries mcp`](docs/mcp.md).

The [termseries skill](skills/termseries/SKILL.md) helps an agent choose a
source and mode, export a chart and check the result. Preview and install the
bundled skill offline using an existing termseries installation.

```sh
termseries skills install --dry-run
termseries skills install
termseries skills status
```

See [Install the termseries skill](docs/skills.md) for agent selection,
project installations, updates and removal.

For scripting, see [Automation](docs/automation.md). For changes to the
repository itself, start with [AGENTS.md](AGENTS.md).

## What it supports

- Five sources: Yahoo Finance, Polymarket, Home Assistant, Obsidian and CSV.
- Absolute, indexed, log, drawdown, returns, relative, cumulative, delta, seasonal, ridge, event-aligned and rank charts.
- [Choose an indexed baseline](docs/choosing-a-mode.md) with `--mode indexed --baseline end` to finish every series at 100, or use a date such as `--baseline 2026-01-06`.
- Missing-interval line breaks, step styles, timezone display and flexible time ranges.
- Yahoo US stock intraday charts with pre-market and after-hours prices, and a
  [trading-time axis](docs/sources/yahoo.md#trading-time-axis-one-shot-intraday-charts) that skips closed hours.
  For [US-market CSV files](docs/sources/csv.md#trading-time-for-us-market-series), use `csv --time-axis trading --market us`.
- [Two y-axes](docs/modes.md#two-y-axes) with separate legends for series in different units.
  Place `--right SERIES` and `--right-unit UNIT` before the source command. Home Assistant series in two
  units get an axis each automatically, and `--legend-loc` and `--right-legend-loc` fix where each legend goes.
- [Long-term Home Assistant statistics](docs/sources/hass.md#older-data-long-term-statistics) with
  `hass --statistics day`, for months of history beyond the recorder's raw states.
- Inline terminal graphics, PNG files and a Textual UI that can reload or watch its source.
- Optional interactive HTML, embeddable fragments and direct Python rendering.
- [CSV and JSON files](docs/output.md#data-files) of the charted values with `--output data.csv`, or `--format csv` for stdout.

Compare distributions by period with ridge mode:

```sh
termseries --mode ridge --cycle quarter --ridge-values returns --ridge-layout overlay yahoo TSLA NVDA --last 2y
```

Ridge defaults to raw values and a separate row per series and period. See
[Ridge distributions](docs/modes.md#ridge-distributions) for both parameters.

Compare series from their own first observations with
`termseries --mode aligned yahoo TSLA NVDA --last 5y`, or provide explicit events
with repeated `--align SERIES=TIMESTAMP` options. See
[Event-aligned comparisons](docs/modes.md#event-aligned-comparisons).

Compare positions over time with `termseries --mode rank yahoo TSLA NVDA AAPL --last 1y`.
[Rank comparisons](docs/modes.md#rank-comparisons) explains tie lanes and missing data.

Add an offline control bar to a browser export:

```sh
termseries --backend plotly --controls --output viewer.html --open yahoo TSLA NVDA --last 2y
```

Switch modes, line styles, theme, and mode-specific settings without a server.
See [Browser controls and data lifecycle](docs/browser-controls.md) for settings,
button behavior, snapshots, and visibility versus calculation inputs.

To load different source inputs from the browser, run a local viewer (all
source subcommands are supported):

```sh
termseries --backend plotly --serve --port 8765 --open yahoo MSFT AAPL --last 2y
```

For Yahoo charts, termseries checks the reported session times against
the NYSE calendar in [`holidays`](https://pypi.org/project/holidays/). We use it
instead of `exchange-calendars` to avoid installing pandas; see
[why](docs/sources/yahoo.md#calendar-check).

## Documentation

The detailed guides live in [`docs/`](docs/index.md) and are published on
[GitHub Pages](https://deeplook.github.io/termseries/):

| Topic | Guide |
| --- | --- |
| Installation and first chart | [Quick start](docs/getting-started.md) |
| CLI options and time ranges | [CLI](docs/cli.md) · [Time ranges](docs/time-ranges.md) |
| Data sources and formats | [Yahoo](docs/sources/yahoo.md) · [Polymarket](docs/sources/polymarket.md) · [CSV](docs/sources/csv.md) · [Home Assistant](docs/sources/hass.md) · [Obsidian](docs/sources/obsidian.md) |
| Modes, gaps and overlays | [Chart modes](docs/modes.md) · [Seasonal](docs/seasonal.md) |
| Browser charts and Python | [API and embedding](docs/browser.md) · [Renderer gallery](docs/gallery.md) |
| Appearance and output | [Configuration](docs/configuration.md) · [Styles](docs/styles.md) · [Output](docs/output.md) |
| Development and docs preview | [Development](docs/development.md) |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). To preview or build the documentation:

```sh
uv sync --extra docs
uv run --extra docs mkdocs serve
uv run --extra docs mkdocs build --strict
```

## License

[MIT](LICENSE)
