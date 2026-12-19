# Interactive terminal UI

![Termseries TUI with period, ratio, mode, palette and source controls above an indexed comparison chart](assets/termseries-tui.png)

*Programmatic capture of the real TUI and its chart layer, using deterministic
synthetic demo data rather than historical TSLA/NVDA prices.*

Launch the Textual interface with `-i` or `--interactive`:

```sh
termseries -i yahoo TSLA NVDA
termseries -i csv readings.csv
termseries --mode seasonal --cycle 1w -i yahoo TSLA --last 6mo
termseries --reload 30 -i hass sensor.power_consumption --last 1d
```

The TUI defaults to `--ratio fit`, filling the available chart area. Pass an
explicit ratio such as `--ratio 4:1` to preserve that aspect ratio instead.

The TUI uses Matplotlib PNGs. It has controls for source items, period, aspect
ratio, chart mode and color cycle. The period menu includes custom durations and
fixed from/to bounds. Initial `--from`/`--to` values seed a selected range.

Choose **Indexed (start)** or **Indexed (end)** in the mode menu. Launch with
`--mode indexed --baseline 2026-01-06` to add that date as a third choice.
See [Choosing a chart mode](choosing-a-mode.md) for the calculation.

Source inputs accept quoted items containing spaces. Chart resizing is debounced
and uses cached observations. Reloading fetches new observations using the current UI selections and launch
settings. `--reload` accepts positive integer seconds (`30`) or an integer with
a lowercase suffix: `30s`, `5m`, `1h`, or `1d`. `0` disables it (the default).
Yahoo and Polymarket need at least `30s`.
Fractions, compound durations, spaces, and calendar units are not accepted. The seasonal cycle is set at launch with `--cycle`,
not changed through a cycle dropdown.

## Keep the chart current

Add `--watch` to follow a source without choosing an interval:

```sh
termseries -i --watch yahoo BTC-USD --last 1d
termseries -i --watch --reload 2m polymarket MARKET
termseries -i --watch hass sensor.power_consumption --last 1d
termseries -i --watch csv readings.csv
```

| Source | With `--watch` |
| --- | --- |
| Yahoo, Polymarket | Fetches every 60 seconds |
| Home Assistant | Fetches as often as the busiest sensor changes, between every 10 seconds and every 5 minutes. With `--statistics`, every 5 minutes |
| CSV | Checks the files twice a second and redraws only after a change |
| Obsidian | Not followed; the TUI starts with a notice |

`--reload` sets another interval, except for CSV. It also reloads any source on
a plain timer without `--watch`. The menu row shows the state and the time of the
last update.

- A date range that ended in the past cannot grow, so it is not fetched again.
- Fetches run in the background. Only the applied inputs are fetched, and an
  update waits while a dialog is open.
- A failed update keeps the last chart. The wait doubles after each failure, up
  to 10 minutes, or the chosen interval if that is longer.
- A half-written last line in a CSV is given 2 seconds to complete. Rows arriving
  quickly share one redraw per second.

| Key | Action |
| --- | --- |
| `?` or `Ctrl+H` | Help |
| `Left` / `Right` | Move between controls |
| `Ctrl+Y` | Copy current PNG to the clipboard |
| `Ctrl+R` | Toggle auto-reload, or pause and resume `--watch` |
| `Esc` or `Ctrl+D` | Quit |

The clipboard can be limited by SSH/container boundaries. Browser charts provide
client-side snapshot interaction instead; `--backend plotly` cannot be combined
with `--interactive` or `--reload`.

## Observation reuse

Changing ratio, palette, or chart mode redraws loaded observations without a new
source fetch. Enter applies source-input edits; unsubmitted text does not change
the data used by redraws or auto-reload. Reordering loaded inputs reuses their
observations. For sources whose input names match series names, adding an input
fetches only missing inputs; expanded selectors such as CSV files retain their
request-level identity.

Each source declares which request windows have compatible sampling. Raw CSV,
Home Assistant, and Obsidian observations can reuse wider cached duration windows.
Yahoo requires matching sampling intervals; Polymarket requires matching native
history intervals (and retains its launch-time fidelity). CSV with `--resample`
reuses only identical periods because trimming before aggregation changes edge
buckets. Finer resolution, wider windows without cached coverage, and incompatible
requests fetch again. Full-history (`max`),
`auto`, and calendar-relative periods are reused only for matching requests.
Explicit date ranges are filtered from cached fetch results where compatible.
The cache retains raw observations before range filtering and gap processing.

Caches are bounded, held in memory for the viewer session, and have no automatic
freshness expiry. Manual/scheduled reloads fetch the full applied request and
replace the cache after a successful fetch. Incremental fetching is not used.
