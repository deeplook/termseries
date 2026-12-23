# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.0] - 2026-12-23

### Added
- `--interactive --watch` keeps the TUI chart current in the way that suits the source. Yahoo and Polymarket are polled every minute, Home Assistant as often as its sensors change, and CSV files are redrawn when they change. `--reload` sets another polling interval. The menu row shows the state and the last update.
- `termseries mcp` runs an MCP server with three typed tools for coding agents. `fetch` stores one item and returns a reference, `plot` draws references to a PNG and `compare` returns correlation, ratio and spread. Equal requests give equal references and chart paths, below `.termseries/` or `--root`. Install it with `pip install 'termseries[mcp]'`.
- `capabilities --json` reports `mcp.available`.
- The coding agent skill covers the MCP tools, in a reference generated from the server.
- `--output data.csv` and `--output data.json` write the values of a chart instead of drawing it, for every source and mode. `--format csv|json` writes them to stdout.
- `capabilities --json` lists `data_formats`.
- `--backend plotly --output pane` opens an interactive chart in a split beside the caller, and `termseries show chart.html` opens a saved one. Both need [terminal-browser](https://github.com/zenbu-labs/terminal-browser). With `--serve` the live viewer opens there. Later charts reuse the pane, and `--split`, `--pane-size` and `--new-pane` work as for PNG panes.
- `capabilities --json` reports `html_panes`, and `--metadata` names the saved page in `html`.
- The coding agent skill explains how to open, read and operate such a chart.

### Changed
- `csv` now defaults to `--last auto`: the x-axis fits the data instead of extending to now, so older files are no longer squeezed to the left edge. Pass `--last max` for the previous view.
- The TUI fetches scheduled reloads in the background, so a slow source no longer blocks input. Repeated failures are reported once instead of on every reload.
- An `--output` path that ends in `.csv` or `.json` used to receive a PNG and now receives data.

## [0.7.0] - 2026-12-18

### Added
- Indexed charts accept `--baseline start|end|YYYY-MM-DD`. Choose Indexed (start) or Indexed (end) in the TUI and Plotly controls, or return to a date supplied at launch.
- Added `csv --time-axis trading --market us` (with `--extended-hours`) to remove closed US market hours from CSV series, indices included, in PNG and Plotly output. Sessions come from the NYSE calendar; a value outside them stops the chart with a message naming the series and time. `termseries.trading_time.us_clock` builds the clock for Python callers of `build_figure`, and `TradingClock.positions` maps timestamps to axis positions.
- Added `--legend-loc` and `--right-legend-loc` to fix where a legend goes: `below` the plot, or in a corner or on a side inside it. They work in PNG and Plotly charts, and `--legend-loc` in the TUI. The default, `auto`, is unchanged; a legend you fix stays put and the other one avoids it.
- `hass` charts of series in exactly two units, such as temperature in °C and humidity in %, now draw a y-axis for each instead of one shared axis. This works in the absolute, log, cumulative and delta modes for one-shot charts. `--axes single` keeps one axis, and `--right` or `--unit` take precedence.
- `hass --statistics hour|day|week|month` plots Home Assistant's long-term statistics, which outlive the recorder's raw history (purged after 10 days by default), with `--statistics-type mean|min|max|state|sum` choosing the value. It reads the websocket API through the new `hass` extra (`pip install 'termseries[hass]'`).
- The `--serve` viewer shows when the displayed data was last fetched.
- `termseries demo` draws a fourth chart with extended hours on the trading-time axis.
- Added `yahoo --extended-hours` to include pre-market and after-hours prices in intraday charts, on either time axis.
- Plotly charts now mark single points between two gaps in series with more than 100 points; they were previously invisible.
- Added `yahoo --time-axis trading` for one-shot Yahoo US equity and ETF intraday charts, compressing verified closed-market spans while keeping real timestamps. It adds a `holidays` dependency, used to check Yahoo's trading days and hours.
- Added `--right SERIES` and `--right-unit` to draw series against a second y-axis on the right with its own unit label, in PNG and Plotly charts (absolute, log, cumulative and delta modes).
- Added `termseries --floating` for Rex charts, `--new-pane` for additional floating windows and `termseries pane toggle` to hide or restore the latest one.
- Added HERDR chart splits and process checks to prevent stale Rex and HERDR pane IDs from routing charts to another session.
- Fitted pane charts redraw from the original observations after a resize without fetching data again.
- New chart panes open below at 50%. Use `--new-pane` for additional splits and `--split` and `--pane-size` to choose their placement.
- Added reusable Rex and iTerm2 chart splits with `--output pane` and `termseries show chart.png`. Use `--ratio fit` to fill the chart pane.
- Updated the coding agent skill to show charts in supported clients and provide a file link or path when previews are unavailable.
- Added `termseries skills` to preview, install, check, update and remove the bundled skill offline.
- Added a portable termseries skill with offline examples for PNG and HTML exports.
- Added `--dry-run`, `--quiet`, `--metadata` and `--error-format json` for scripted exports.
- Added JSON reports for `config`, `info` and the new `capabilities` command.
- Added development checks, including offline PNG and HTML smoke tests with `make smoke`.
- Added `termseries config`, `--config PATH` and `--no-config` to inspect, select or skip saved chart preferences.
- Added dotenv settings for backend, ratio, color cycle, line style, legend and timezone.

### Changed
- Reorganised the modules into packages by responsibility: `sources` (CSV, Home Assistant, Obsidian, Polymarket, Yahoo), `timeseries` (periods, windows, gaps, resampling, timestamps, trading-time clocks, cache), `chart` (preparation, transforms, choices, labels, legend placement and the aligned, rank, ridge and seasonal modes) and `terminal` (detection, graphics, environment, geometry, clipboard and the pane adapters for Rex, HERDR and iTerm2). The live viewer joins `browser`, PNG delivery moves to `render.output` and the Matplotlib themes to `render/styles`. Command line behaviour and the `termseries` and `termseries.cli` imports are unchanged; `termseries.yahoo` and `termseries.trading_time` remain as aliases, and `plt.style.use("termseries.dark")` and `"termseries.light"` still work once `termseries.render` is imported.
- Yahoo now selects the same automatic interval for equivalent `--from` and `--last` durations, requests 90m bars by date when needed, and checks extended hours again after interactive period changes.
- Reject internal fetch-window identifiers in user-entered durations and time bounds, including during dry runs.
- Prevent browser auto-reload intervals above 2,147,483 seconds from overflowing and triggering rapid refreshes.
- With `--right`, each y-axis has its own legend, titled with its unit. Each sits at the spot along its side of the plot, from the edge inwards, where it covers the least data; if none fits, both move below the plot (PNG) or into a row above it (Plotly). Below the plot they run in as few rows as fit, and charts with a given size keep the legends inside the image. The Plotly plot gains about 15% width.
- Legends drop any prefix shared by all series (cut after a separator) and the title shows it as `prefix*`; Plotly hover text keeps the full name. The `(right)` suffix is gone from legend labels.
- `--reload` now needs at least 30 seconds for Yahoo and Polymarket, to avoid rate limits.
- `make check-all` now runs `make verify`. Formatting, cleanup and Docker integration are separate targets.
- Grouped global help by chart size, mode, appearance, output, browser and interactive options.
- Styled the examples in every CLI help screen and moved the CSV explanation off the command line for easier copying.
- CLI commands now share a typed, read-only configuration for each invocation. Custom callbacks can use `get_config(ctx)` from `termseries.cli.config` to access settings.
- Split the CLI into source commands, option handling, rendering and live viewer modules while preserving command syntax and existing Python imports.
- Split Textual interaction, chart refresh, PNG drawing and Plotly rendering into focused modules.
- Separated viewer markup, styles and scripts while keeping offline HTML exports self-contained.

### Fixed
- Out-of-range Unix timestamps now follow normal timestamp validation instead of crashing with an overflow error.
- `yahoo --last max` and `--first` now return daily bars over the whole history instead of quarterly ones.
- `yahoo --from`/`--to` ranges ending in the past, and periods over 10 years, now return the requested interval instead of quarterly bars. Yahoo's intraday history limits are reported.
- Intraday `yahoo` periods over 30 days (5m to 30m) or 5 days (1m) no longer fail when the dates are within Yahoo's history limits, including an open-ended `--from` close to a limit.
- `yahoo --time-axis trading` accepts `--from` and `--to` as well as `--last`.
- The Plotly legend no longer covers the second y-axis's labels and title; with `--right` it sits in the margin beside the axis.
- Successful pane displays no longer leave randomly named PNGs in the working directory. Failed displays still save a fallback PNG.
- Fitted charts now check the pane size before first display so a split that changes during rendering no longer stretches the initial image.
- Added a graphics capability check for unidentified terminals in `demo` and PNG output. Redirected `info` output no longer includes terminal queries.
- Restored Polymarket charts after the retirement of the CLOB price history endpoint and refreshed the CLI examples.
- Standalone rank, aligned and ridge charts can now apply the automatic dark theme without a missing chart reference.

## [0.6.1] - 2026-12-13

### Added
- Offline CSV examples and a README gallery showing indexed, seasonal and interactive charts.

### Changed
- The CLI, TUI and live viewer share inclusive time filtering and gap handling. Seasonal charts wrap data and count cycles in one pass.
- PNG and browser charts share time-series axis labels and units. Both report a clear error when no plottable values remain.

### Fixed
- Short PNG time ranges that cross a clock change show UTC offsets to distinguish repeated hours.
- The README gallery expands each chart to the available width on narrow screens.
- Relative PNG charts now leave gaps where the denominator is zero.
- Returns and delta charts no longer display a single observation as a change.
- Logarithmic PNG charts now treat nonpositive values as gaps, matching browser charts.
- CSV examples now use a downloadable sample and fit the chart to its dates.

## [0.6.0] - 2026-12-07

### Added
- Ridge density charts with seasonal cycles, raw/returns/delta values, stacked or overlaid layouts, consistent series colors, and sample counts
- Event-aligned charts with automatic elapsed-time units, optional per-series event timestamps, and raw or indexed values; exact event and indexing-baseline timestamps remain available in browser hover details
- Rank charts with competition ranks, selectable axis orientation, sloped or stepped connections, and alternating colors or curved connections for ties
- Explicit chart pixel dimensions through `--width` and `--height`
- `--ratio fill` for viewport-filling Plotly pages and container-filling HTML fragments
- Offline browser controls using views prepared by the existing Python renderers
- A live browser viewer for all sources through `--serve`, with editable source inputs, immutable snapshots, calculation selections, manual refresh, and on-demand mode calculations
- `--host` and `--port` for the live viewer; localhost remains the default, with documentation of unauthenticated access and trusted-network use
- Duration values for `--reload`: integer seconds or integers with `s`, `m`, `h`, or `d` suffixes, retaining `0` to disable; scheduled browser reloads with editable intervals and pause/resume controls
- Browser navigation with an Auto/Dark/Light theme button and Beta badge, separate Chart settings and Mode options panels, accessible refresh icons, and keyboard/hover tooltips
- Browser legend controls for individual curves or whole source series, plus Shift-click to toggle a source group
- Automated browser regression coverage and documentation for embedded-terminal image protocol overrides in Herdr and Rex

### Changed
- Interactive viewers reuse bounded in-memory source observations for redraws, compatible ranges, and input sets; missing inputs are fetched where series map directly to inputs
- Cache compatibility is declared by each source: raw CSV, Home Assistant, and Obsidian support narrower duration windows; Yahoo and Polymarket retain interval checks; resampled CSV keeps period-specific requests
- Manual and scheduled reloads continue to fetch the full applied request; incremental fetching is deferred
- TUI redraws and reloads use applied inputs rather than unsubmitted edits
- Aligned PNG legends show only series names instead of verbose event/baseline timestamps
- Package and CLI version strings read installed metadata generated from the sole version definition in `pyproject.toml`
- Plotly dependency supports versions from 6 up to, but excluding, 8

### Fixed
- Browser templates load as UTF-8 on Windows, and viewer ports use exclusive binding where supported
- Terminal `--ratio fit` uses window and cell dimensions, leaving a row for the shell prompt; explicit pixel dimensions take precedence
- Live viewer refreshes preserve manual zoom and pan ranges and applied controls; failed loads retain the chart, controls, and cached observations
- Newly added browser inputs are included when all calculation series were selected, while deliberate compatible subsets remain selected
- Browser scheduled reloads preserve interval and paused state across refreshes and source loads
- Home Assistant refreshes detect sensor units instead of retaining stale labels
- Browser seasonal curves retain distinct palette colors
- Ridge duration cycles share an origin across series so corresponding periods align
- Renderers respect configured style font sizes, and the browser header retains compact spacing

## [0.5.0] - 2026-11-16

### Added
- PyPI release publishing with signed provenance attestations through the PyPA Trusted Publishing action
- TUI screenshot and interactive indexed, gap, and seasonal examples embedded in the documentation guides
- Searchable MkDocs Material documentation on GitHub Pages, with topic guides, API examples, and the renderer comparison gallery
- Browser/Python usage guide with TSLA/NVDA indexed examples, embedding, sizing, theme options, and gap/seasonal preparation
- `--html-fragment` exports a self-contained Plotly chart for insertion into an existing HTML page, sized relative to its container
- Optional `browser` extra with `--backend plotly` for offline interactive HTML charts, gap handling, timezone-aware labels, and `--open`
- CI now also runs the test suite on Python 3.14 and 3.15, in addition to 3.10-3.13

### Changed
- README condensed into installation, quick start, and links to the detailed guides

### Fixed
- ISO time bounds ending in `Z` now parse on Python 3.10, matching newer Python versions
- Local MkDocs previews retain the public site URL in canonical links and sitemaps

## [0.4.0] - 2026-09-01

### Added
- `csv`: a headered file with more than one value column now plots every column by default (labelled `<stem>.<column>`), instead of silently reading only the first; append `:col1,col2` to a path to select specific columns instead
- TUI: the tickers input now supports quoted, space-containing items (e.g. a column-selected CSV path) via shell-style parsing, instead of naive whitespace splitting
- `obsidian`: new data source that plots numeric YAML-frontmatter fields from Obsidian daily notes (`termseries obsidian vault/Daily:field1,field2`); dates are parsed from the `YYYY-MM-DD.md` filename or a `date:` frontmatter fallback

## [0.3.0] - 2026-08-06

### Added
- `--mode seasonal` wraps a multi-cycle series into overlaid per-cycle lines (e.g. one line per year), with `--cycle year|quarter|<duration>` (default `year`) controlling the cycle length. Quarters and week-length (`1w`/`7d`) cycles are calendar-aligned (Monday-start for weeks); the x-axis label, tick format, and whether the timezone is shown all adapt to the chosen cycle. Works with `--interactive` (`-i`) too
- `--title` sets a custom chart title, overriding the auto-generated one
- `--legend`/`--no-legend` toggles the series legend (default: shown)
- X-axis tick labels are only rotated when they'd actually overlap horizontally at the rendered figure size, instead of always rotating
- TUI Period menu: "from-to…" option opens a modal to pick an explicit date range, matching the CLI's `--from`/`--to`; partial dates (e.g. `2024-05`) are zero-padded to a full timestamp
- Launching with `-i` and `--from`/`--to` now seeds that range as a pre-selected Period entry in the TUI instead of being rejected

### Fixed
- `--from`/`--to` (CLI and TUI) now pad partial dates direction-aware: `--from` rounds down to the start of the given granularity, `--to` rounds up to its end (calendar-aware month lengths). Previously both rounded down, so e.g. `--from 2025 --to 2026` resolved to `2026-01-01T00:00:00` as the end bound and silently dropped any data that only existed within 2026
- Yahoo: `--from`/`--to` windows reaching up to "now" (CLI and TUI) now request a properly sized native range instead of always `range=max`. Yahoo silently coarsens `interval=1d` data to monthly/quarterly bars when `range=max` is requested for a long-lived ticker (e.g. `--from 2026` on TSLA/AAPL returned ~1 point/month instead of daily data), even though the actual requested window was narrow
- An omitted `--to` no longer freezes the range end to the CLI's invocation time; it now stays open-ended ("up to now"), which matters for the TUI's live re-fetching -- a frozen end quickly looked "in the past" relative to a freshly recomputed "now", silently falling back to fetching `range=max` (and its known interval-coarsening) instead of a properly sized window
- `hass` charts now anchor the x-axis to "now" for `--last max` (like `csv` already did), so a sensor that stopped reporting shows up as a visible trailing gap instead of the chart silently rescaling to hide it. Previously only `csv` honored `max` vs `auto`; `hass` treated them identically
- `--gaps` is now honored in interactive mode (`-i`/`--interactive`); previously it only applied to the non-interactive one-shot render

## [0.2.0] - 2026-08-04

### Added
- Windows support: CI now runs the test suite on `windows-latest`

### Fixed
- Terminal capability detection no longer crashes on Windows, where `termios`/`tty` don't exist
- Force matplotlib's headless `Agg` backend so rendering doesn't probe for a missing Tk install
- Auto-generated output filenames sanitize characters (e.g. `:`) that Windows rejects in paths
- `fitbit-to-csv` now closes its sqlite3 connection explicitly, fixing temp-directory cleanup on Windows

## [0.1.0] - 2026-08-04

### Added
- Initial release
- Data sources: Yahoo Finance, Home Assistant, and local CSV files
- Chart modes: absolute, indexed, log, drawdown, returns, relative, cumulative, delta
- Terminal inline image rendering: Kitty, iTerm2, Sixel, with PNG file fallback
- Interactive Textual TUI with live input, auto-reload, and clipboard copy
- Configurable aspect ratio, color cycles, and custom `.mplstyle` themes
- Dark/light terminal theme detection
- CI, PyPI Trusted Publishing with attestations, and Docker support
