# Output

## Data files

To get the numbers without a chart, name a `.csv` or `.json` file, or write to
stdout with `--format`:

```sh
termseries --output stocks.csv yahoo TSLA AAPL --last 1y
termseries --output stocks.json yahoo TSLA AAPL --last 1y
termseries --format csv yahoo TSLA | head
```

This works for every source and [mode](modes.md). You get the values that the
chart would show, so `--mode indexed` writes series that start at 100. The default
mode, `absolute`, writes the values as fetched.

CSV has one column per series and one row per time. A cell is empty where a series
has no value at that time or the value is undefined. The default mode's file can be
plotted later with `termseries csv stocks.csv`. JSON keeps the series apart, with
`null` for undefined values:

```json
{"schema_version": 1, "mode": "absolute", "period": "1y", "x": "time",
 "series": {"TSLA": [["2026-01-02T14:30:00+00:00", 438.07]]}}
```

The first column, or `x` in JSON, depends on the mode:

| Mode | First column | Values |
|---|---|---|
| `aligned` | `elapsed_days` since the event | As chosen by `--aligned-values` |
| `ridge` | `value` | Density per period, with a peak of 1 |
| `seasonal` | `time` in the shared year 2000 | One column per series and cycle |
| All others | `time` with the offset of `--tz` | The charted values |

Options that only change the drawing, such as `--theme` or `--title`, have no
effect. Those that ask for another kind of output, such as `--interactive`,
`--copy` or `--width`, are rejected, and so is `--gaps`. Units are not included.

## Matplotlib PNG output

Use `--output` to control where the rendered PNG goes:

| Value | Behaviour |
|---|---|
| *(omitted)* or `auto` | Inline display if the terminal supports it; otherwise write an auto-named file |
| `pane` | Display in a split and save a PNG only if display fails. Plotly charts open in [terminal-browser](#interactive-charts-in-a-pane) |
| `inline` | Force inline display; warn and fall back to file if no protocol detected |
| `-` | Write raw PNG bytes to stdout (no terminal escape sequences — useful for piping) |
| `path/to/file.png` | Write to the named file |

```
termseries --output chart.png yahoo TSLA
termseries --output - yahoo TSLA | display   # pipe to ImageMagick
termseries --output inline yahoo TSLA
```

Use `--protocol` to override which inline graphics protocol is used (default: `auto`):

| Value | Protocol |
|---|---|
| `auto` | Use terminal identifiers, then query for graphics support (default) |
| `kitty` | Kitty Terminal Graphics Protocol |
| `iterm2` | iTerm2 OSC 1337 Inline Images Protocol |
| `sixel` | Sixel graphics |

This is especially useful inside tmux or other multiplexers where terminal detection can fail:

```
termseries --output inline --protocol iterm2 yahoo TSLA
```

One-shot plots default to a 4:1 aspect ratio rather than the terminal's aspect
ratio. Use `--ratio fit` to size a PNG to the current terminal's columns, rows,
and cell pixel dimensions, leaving one row for the shell prompt:

```sh
termseries --ratio fit yahoo AAPL
```

This also applies when saving the PNG to a file. Explicit `--width` or `--height`
takes precedence over terminal fitting. The interactive TUI (`-i`) defaults to
`fit` and resizes its chart when the window changes; a one-shot plot uses the
window dimensions at rendering time.

### Reusable chart panes

Use a separate split when an agent captures shell output or you want the
chart to stay visible beside your prompt. By default, the first chart opens
**below** the originating pane and takes **50%** of its height. Later commands
from the same origin update that viewer. Close the split or press Ctrl+C in
it to stop the viewer.

```sh
termseries --output pane --ratio fit --mode indexed yahoo --last 6mo AAPL MSFT TSLA
termseries --output pane --pane rex csv sensors.csv --last auto
termseries show chart.png
termseries --pane iterm2 show chart.png
termseries --output pane --pane herdr --ratio fit csv sensors.csv --last auto
```

To keep several charts visible, run one command per chart. This Rex example
creates a reusable chart below your shell, then adds a separate chart on
the right. The third command updates the first chart and leaves the second
one in place.

```sh
termseries --output pane --ratio fit yahoo --last 6mo AAPL
termseries --output pane --ratio fit --new-pane --split right --pane-size 40 yahoo --last 6mo MSFT
termseries --output pane --ratio fit --reuse-pane yahoo --last 6mo TSLA
```

With tiled output, `--new-pane` creates another independent split. You can also use
`termseries --new-pane show chart.png`. Placement only affects creation.
To change an existing split, use the terminal's layout controls.

- Rex accepts `--split below`, `above`, `right` or `left`. The new pane gets
  `--pane-size` percent (1–99) of the originating pane's remaining height
  or width. Each split keeps focus in the originating pane.
- HERDR supports `below` and `right` with `--pane-size`. The percentage
  always describes the new chart pane. The original pane keeps focus.
  Use a Kitty graphics capable outer terminal and a shell that supports
  `exec`. The integration uses `herdr pane process-info`, `split` and `run`
  from the local CLI, tested with HERDR 0.9.5.
- The iTerm2 integration supports `below` and `right` at 50%. Unsupported
  placement gives a diagnostic and leaves the exported PNG available.

For a chart below your HERDR shell, run this from the originating pane.

```sh
termseries --pane herdr --output pane --split below --ratio fit yahoo AAPL
```

HERDR 0.9.5 offers [plugin overlays and popups](https://herdr.dev/tui/docs/plugins/).
An overlay zooms a pane temporarily. A popup takes keyboard input until
it closes. To keep the shell usable alongside the chart, termseries uses
HERDR splits. Selecting `--pane herdr` with `--floating` or `pane toggle`
returns an error before opening a pane.

Save defaults with `PANE`, `SPLIT`, `PANE_SIZE` and `NEW_PANE` in your
[configuration file](configuration.md). With `NEW_PANE=true`, pass
`--reuse-pane` to target the original viewer or create it if absent.

Use `--ratio fit` to render at the chart pane's own width and height, including
the last row. After a drag or layout change settles, the viewer redraws
the chart at the new size, including the axes, labels and legend. It reuses
the plotted observations in memory. Resizing requires no additional data fetch. Explicit pixel sizes take precedence over fitting.
Fixed-size charts and images opened with `show` remain static PNGs.
After upgrading, close old viewers once to start fresh ones.

Successful `--output pane` displays stay in memory and leave no PNG on disk.
If you request `--metadata`, its `output` field reads `pane`. If display fails,
termseries warns and saves a unique `termseries_*.png` in the current
directory. The metadata then reports its path. Fallback files and files
from earlier versions remain until you remove them.

Use `show` to display an existing PNG without fetching data again. It exits
with an error if delivery fails. To choose a filename, use `--output chart.png`
followed by `termseries show chart.png`.

Run locally in the originating terminal. Before opening or reusing a Rex
or HERDR split, termseries checks `REX_BLOCK` and `HERDR_PANE_ID` against
the live processes in each candidate pane. The shell or foreground process
must be the caller or one of its ancestors. When both hosts match, the
closest ancestor wins. Use `--pane herdr` or `--pane rex` to restrict the
choice to one host. The same check applies.

A detached agent daemon can inherit a pane ID from an unrelated session.
If the origin is ambiguous or unverified, automatic selection stops.
Run `termseries show chart.png` on the fallback PNG from the intended pane.
With neither ID set, automatic selection checks `ITERM_SESSION_ID` on macOS.

Rex needs its CLI on PATH or in the installed macOS app and uses Kitty graphics.
iTerm2 uses
AppleScript and its native inline images. macOS may ask you to allow
Automation access. The viewer must be able to run the same Python
environment as the CLI. A private local socket carries the image bytes and, for fitted charts,
the plotted data and figure settings needed for redraws.

Use the default `--protocol auto` with panes. Interactive and SSH sessions do
not support pane display. Plotly charts use
[another program](#interactive-charts-in-a-pane). Captured output and terminal graphics
are independent here. Only the viewer writes image escapes.

### Interactive charts in a pane

Plotly charts can open beside your shell with zoom, hover and the viewer's
controls. This needs [terminal-browser](https://github.com/zenbu-labs/terminal-browser),
a separate program that runs Chromium in a terminal pane on macOS and Linux.

```sh
termseries --backend plotly --output pane yahoo AAPL
termseries --backend plotly --controls --output pane --split right csv sensors.csv
termseries --backend plotly --serve --output pane yahoo AAPL
termseries show chart.html
```

- The chart fills the pane unless you pass a ratio or size.
- A later chart replaces the one in the pane, unless you went to another page
  there. `--new-pane` keeps both.
- `--split` takes `below`, `above`, `left` or `right`. `--pane-size` is limited
  to 20–95 percent. `--floating`, `--open` and `--html-fragment` are rejected.
- In Rex and HERDR the originating pane is checked first, as for PNG panes.
  In Rex the keyboard focus returns to the pane that had it.
- Pages are kept in `~/.cache/termseries/html`, readable only by you. The 20
  newest remain. If the pane cannot be opened, the command prints the path of
  the page instead.
- With `--serve`, the page stops responding to data requests when you stop the
  command.

Before installing terminal-browser, note that its first start links a skill into
the configuration of installed coding agents and turns on terminal images in VS
Code and similar editors. Version 0.19.0 does not link the skill if
`~/.local/state/terminal-browser/skills-choice` already contains `no`. It also
sends usage data unless you run `terminal-browser config set telemetry.usage off`
and `terminal-browser config set telemetry.crashReports off`.

termseries was tried with version 0.19.0 in Rex on macOS.

### Floating charts in Rex

Run these commands from the same Rex block. The first opens a chart across
the bottom 40% of the window, keeping the tiled layout and focus intact.
The second explicitly selects Rex and opens a second chart slightly higher.
The third updates that second window. The last hides it. Run the last command
again to restore the chart without fetching data.

```sh
termseries --floating --mode indexed yahoo --last 6mo AAPL MSFT TSLA
termseries --pane rex --floating --new-pane yahoo MSFT
termseries --floating yahoo TSLA
termseries pane toggle
```

For an offline example from the checkout, run
`uv run termseries --floating csv docs/assets/sensors.csv --last auto`.
Use `termseries --floating show chart.png` to display an existing PNG.

- `--floating` implies `--output pane`. New charts default to `--ratio fit`
  and redraw on resize. Explicit dimensions and ratio preferences still apply.
- Automatic host selection uses the originating terminal. Only Rex supports
  floating charts. In nested sessions use `--pane rex` to select Rex explicitly,
  including with `termseries --pane rex pane toggle`.
- Each `--new-pane` opens another independent floating window. Move or resize
  it in Rex. `--reuse-pane` and `pane toggle` target the newest open floating
  chart from this block, even when minimized. Close it to target the previous
  open chart. When all are closed, the next chart opens a new window.
  Updating a window replaces its chart. Use `--new-pane` to keep both plots.
- For tiled charts use `--output pane` alone. `--split` and `--pane-size`
  apply only to splits. Tiled and floating charts have separate reuse targets.

Rex IDs and a lock remain under `~/.cache/termseries/rex/` for reuse.
Chart data stays in memory. The usual pane PNG fallback applies if delivery fails.

#### Hide and restore a floating chart

On macOS, press **Option+Command+M** (⌥⌘M) for Rex’s **Minimize Floating
Window** action. Press it again to restore the chart. This also works from
a remote Rex client. No extra shortcut or configuration is needed.

For scripts and coding agents, `termseries pane toggle` targets the latest chart
owned by the originating block, even with multiple floating windows.

### Automatic detection and embedded terminals

The demo and individual PNG charts use the same detection rules. Try these
commands in each terminal, including embedded terminals such as Herdr or Rex.

```sh
termseries info
termseries demo
```

With automatic output, termseries first checks terminal identifiers. It uses
Kitty graphics for Kitty and Ghostty, iTerm2 images for iTerm2, and Sixel
for WezTerm, VS Code, foot and mlterm.

If the terminal is unidentified, termseries asks it about graphics support
and waits up to 300 ms per chart. It prefers a positive Kitty reply, then
iTerm2 file support, then Sixel. The query requires a foreground Unix
terminal with stdin and stdout connected to the same TTY and no pending
input. Redirecting output skips inline rendering. With no detected protocol,
automatic output saves a PNG.

`termseries info` shows both environment hints and query results. A terminal
multiplexer may suppress replies even when it can display images. If you have
verified that Kitty graphics work in that terminal, you can bypass detection
for all four demo charts.

```sh
termseries --output inline --protocol kitty demo
```

Use `iterm2` or `sixel` instead for those protocols. With `--output auto`,
a protocol override still requires a recognized terminal or a positive
probe. Even forced inline output requires stdout to be a TTY. To save these
overrides for a particular terminal, see [Configuration](configuration.md).

### Pixel dimensions

Set output dimensions in pixels with `--width` and `--height`. If you provide
only one dimension, the CLI infers the other using `--ratio` (4:1 by default).
If you provide both, they define the size; when `--ratio` is also explicit,
the dimensions must match it. These options apply to one-shot PNG and HTML output;
the interactive TUI sizes charts to the terminal instead.

```sh
termseries --width 1920 --height 1080 --output chart.png yahoo TSLA AAPL MSFT
```

Both options can be persisted in `termseries.env`:

```ini
# termseries.env
OUTPUT=inline
PROTOCOL=kitty
```

Precedence (highest to lowest): CLI flag → config file → auto-detection.

## Plotly HTML output

`--backend plotly` writes self-contained HTML. `--output auto` saves an automatically
named `.html` file; `--output report.html` writes an explicit path; `--output -`
writes UTF-8 HTML to stdout. `--open` opens a saved file. `--html-fragment` exports
markup and scripts for an existing document. `--ratio fill` makes the chart cover the
whole browser viewport (or, with `--html-fragment`, its container). Inline PNG protocols and clipboard
copy are not supported by this backend.

For Plotly HTML, `--width` and `--height` set the chart's CSS pixel dimensions.
If only one is provided, the other is inferred using `--ratio`.

See [Browser charts and Python](browser.md) for embedding, size/theme settings,
and the distinction between browser snapshots and the live terminal UI.
