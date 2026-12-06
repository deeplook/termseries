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

Source inputs accept quoted items containing spaces. Chart resizing is debounced
and uses cached observations. Reloading fetches new observations using the current UI selections and launch
settings. `--reload` accepts positive integer seconds (`30`) or an integer with
a lowercase suffix: `30s`, `5m`, `1h`, or `1d`. `0` disables it (the default).
Fractions, compound durations, spaces, and calendar units are not accepted. The seasonal cycle is set at launch with `--cycle`,
not changed through a cycle dropdown.

| Key | Action |
| --- | --- |
| `?` or `Ctrl+H` | Help |
| `Left` / `Right` | Move between controls |
| `Ctrl+Y` | Copy current PNG to the clipboard |
| `Ctrl+R` | Toggle auto-reload |
| `Esc` or `Ctrl+D` | Quit |

The clipboard can be limited by SSH/container boundaries. Browser charts provide
client-side snapshot interaction instead; `--backend plotly` cannot be combined
with `--interactive` or `--reload`.
