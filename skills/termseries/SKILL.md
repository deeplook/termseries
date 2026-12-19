---
name: termseries
description: Use the termseries CLI to plot timestamped CSV data, Yahoo Finance or Polymarket history, Home Assistant sensors, or Obsidian daily notes. Show a chart in chat or a terminal pane, or export a verified PNG or standalone HTML report.
---

# Termseries

Start from the requested data, dates and destination. Use the user's installed
`termseries` or run from a source checkout with `uv run termseries`. In a
checkout, check the project path if help differs from these examples.
Check the installed command before assuming that optional HTML support
or automation flags are available.

```sh
termseries --no-config capabilities --json
```

Read `backends.plotly.available` before promising an HTML chart. If the
command is missing, inspect `termseries -h` and use the supported flags.
Preserve the user's selected backend, time zone and settings. For repeatable
exports independent of saved preferences, use `--no-config`.

- If the client offers the termseries MCP tools `fetch`, `plot` and `compare`,
  use them for data, PNG charts and numbers. See [MCP tools](references/mcp.md).
  Use the CLI for HTML, panes, the terminal UI and everything else.
- Pick the source syntax and period in [Sources](references/sources.md).
  Use `--extended-hours` for pre-market and after-hours prices and
  `--time-axis trading` to skip closed hours on one-shot US market charts.
  CSV requires `--market us` with trading time. Yahoo requires intraday bars.
- For different units on one chart, put `--right SERIES --right-unit UNIT`
  before the source. Use the full series name even when legends shorten it.
  Home Assistant series in exactly two units get an axis each without it
  (`--axes single` turns that off).
  Check both legends against the requested axes. `--legend-loc` and
  `--right-legend-loc` (such as `upper-left` or `below`) fix where each
  legend goes; the default `auto` picks the spot covering the least data.
- Choose a transformation and dimensions in [Chart modes](references/chart-modes.md).
- To get the numbers instead of a chart, use `--output data.csv` or
  `--output data.json`, or `--format json` for stdout. The values are those of
  the chosen `--mode`. Do not read values off a picture.
- Adapt [offline chart examples](references/examples.md) for PNG, HTML or Rex windows.

Put global options before the source and source options after it. Use
`--dry-run` to validate arguments and local paths without contacting a provider.
A preview does not establish that observations are available.

For an artifact, use an explicit output file in the workspace and a separate
metadata file. Choose unused paths unless replacing an existing artifact was
requested. Use `--quiet --error-format json` for batch runs. Keep stderr
separate from stdout, especially for binary PNG output.

On failure, read `error.kind` and `error.message` from stderr. Correct usage
errors before retrying. If a provider has no data, report the failed source
and period. Preserve the requested market, outcome and dates unless the user
authorizes a change.

After exit code 0, compare metadata `status`, `output`, `mode`, `period` and
`series` with the request. Decode the PNG and check its dimensions or open
the HTML locally and check its traces. Inspect readability when preparing
a presentation. Deliver the requested files and note missing observations
or other limitations. Avoid sharing credentials or private source paths.

## Show the chart

When asked to show a chart, default to a verified PNG. Respect requests for
a file only or a specific format. Use the first available user-visible option.

For a floating chart, check that `floating_panes` includes `rex` and that
the command runs in the originating Rex block. Use `termseries --floating`
with the usual chart arguments. It implies pane output and defaults to fit.
Add `--pane rex` for explicit selection. Use `--new-pane` to keep the current
plot visible alongside another one. Otherwise the latest open chart is
replaced. From the same block, `termseries pane toggle` hides or restores
that window. Users can also press Option+Command+M on macOS.

HERDR and iTerm2 support splits only. If the user requests a floating
chart there, explain the limitation and offer a split. Keep `--split` and
`--pane-size` off floating commands.

If the user requests a terminal pane, prefer it over an embedded reply.
When the CLI lists `panes` in capabilities and you have a local Rex
(`REX_BLOCK`), HERDR (`HERDR_PANE_ID`) or iTerm2 (`ITERM_SESSION_ID`) origin, use `--output pane`
directly for display-only requests. Add `--ratio fit` to fill the split.
Check the delivery message and skip file and metadata exports unless requested.
For an existing or requested PNG, use `termseries show chart.png` with
its actual path. Use `--pane rex`, `--pane herdr` or `--pane iterm2` for an explicit host.
Use one command per chart. Repeat from the same origin to update the split
or add `--new-pane` before the subcommand to keep another chart
visible. New splits default to below at 50%. This works
with captured stdout. If delivery fails, keep the file and explain why.
If origin verification fails before rendering, offer a command to run
in the user's terminal. Only link a fallback PNG after verifying it exists. Never substitute another pane ID.

### Interactive charts in a pane

When `html_panes.terminal-browser.available` is true in the capabilities, an
HTML chart can open beside the conversation. Use it when the user wants to
explore a chart. Keep PNG as the default otherwise. Never install
terminal-browser yourself: its first start adds files to the configuration
of coding agents and editors.

```sh
termseries --backend plotly --controls --output pane csv sensors.csv --last max
```

Open a saved chart with `termseries show chart.html`.
`--controls` adds the mode and series controls. With `--serve` in place of
`--controls` the page can also refetch data, but the command keeps running, so
start it in the background. A later chart replaces the one in the pane.
`--new-pane` keeps both. `--floating` is not supported.

Operate the page you opened with `terminal-browser action`:

```bash
terminal-browser action -- snapshot -i
terminal-browser action -- select "#mode" drawdown
terminal-browser action -- eval "document.getElementById('chart').data.map(t => [t.name, t.y.at(-1)])"
terminal-browser action done
```

The plot is a drawing, so a snapshot shows the controls but not the values.
Read those with `eval` as above. Finish with `action done`, which clears the
notice that an agent is using the page. If several browsers are open, pick one
from `terminal-browser ls` with `--browser`.

### Order of preference

1. Embed the PNG in the reply using the client's supported image syntax.
   Use the actual artifact URI or workspace path the client can resolve.
2. In a supported terminal, try the chart pane above when chat cannot embed images.
3. Open the saved file in a native preview visible to the user. An image
   inspection tool may show the chart only to you.
4. For interactive charts, preview the standalone HTML in an embedded
   browser when available. Keep the HTML available for download.
5. Use terminal graphics only when the command writes directly to a visible
   terminal with a supported protocol. Never send escape sequences or raw
   image bytes into captured command output or chat.

If a file was saved, link it or give its workspace path. If no preview is
available, say so and summarize one verified takeaway. Never claim the
chart appeared based on a successful export alone. Do not upload a chart
to a hosting service just to display it.
