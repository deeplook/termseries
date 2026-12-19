# CSV files

The `csv` subcommand reads a timestamp followed by one or more value columns. Header
rows are auto-detected and skipped. Timestamps can be ISO 8601 strings or Unix
epochs in seconds. Out-of-range epochs are treated as invalid timestamps.
Blank lines, blank values, and NaN/Inf values are silently skipped.
Naive timestamps (without an explicit offset) are assumed to be UTC.

```csv
2024-01-01T00:00:00Z,20.5
2024-01-02T00:00:00Z,21.0
2024-01-03T00:00:00Z,22.1
```

A two-column file produces one series labelled with the filename stem.
For files with a header and several value columns, termseries plots every
value column by default and labels each series `<stem>.<column>`.

Download [sensors.csv](../assets/sensors.csv) or save this sample as
`sensors.csv` to try the commands below.

```csv
timestamp,temp,humidity
2024-01-01T00:00:00Z,20.5,50.0
2024-01-02T00:00:00Z,21.0,55.0
```

```bash
termseries csv sensors.csv --last auto
```

Append `:col1,col2` to a path to plot only specific columns instead of every
one:

```bash
termseries csv sensors.csv:temp,humidity --last auto
```

The `--last` filters to a now-anchored time window using free-form
`<number><unit>` syntax (e.g. `7d`, `2w`, `3mo`). Special values: `auto`
(default) shows all data with the x-axis fitted to it; `max` shows all data
with the x-axis extending to now, so that a file which stopped growing shows a
gap at the end. The `--unit` option sets the
y-axis label (default: `value`).

For high-frequency data, `--resample` reduces points into fixed, UTC-aligned
buckets before rendering. Use `--aggregate` to select the bucket reducer
(`mean` by default; also `median`, `min`, `max`, `sum`, `count`, `first`, and
`last`). The plotted timestamp is the start of each bucket. For example:

```bash
termseries csv sensors.csv:temp --last auto --resample 1m --aggregate mean --unit °C
```

`--last 1m` means the last minute; use `--last 1mo` for the last month.


## Follow a growing file

`termseries -i --watch csv readings.csv` redraws the chart whenever the file
changes, for example while another process appends rows. See
[Keep the chart current](../tui.md#keep-the-chart-current).

## Trading time for US-market series

`--time-axis trading --market us` removes the hours when the US market is
closed (nights, weekends and holidays), so one session follows the next. It is
meant for series that trade on the NYSE and Nasdaq calendars: stocks, ETFs and
indices such as `^GSPC`. A CSV does not say what it contains, so `--market us`
declares it.

```bash
termseries --tz America/New_York csv indices.csv:SPX,NDX,DJI \
    --from 2026-12-10 --to 2026-12-17 --time-axis trading --market us
```

- The sessions come from the NYSE calendar (09:30 to 16:00 New York time, to
  13:00 on half days), not from the data. Add `--extended-hours` for series that
  hold pre-market and after-hours bars: sessions then run from 04:00 to 20:00,
  or to 17:00 on half days. These times are fixed in termseries; Yahoo's own
  schedule is only used by `yahoo --time-axis trading`.
- Only closures it can verify are removed. Every value must lie inside a
  session, both ends included; otherwise the chart is refused and the message
  names the series and the time. A round-the-clock series (crypto, say) or a
  value on a weekend or holiday therefore cannot be mixed in. Missing bars
  inside a session are not closures and remain visible gaps.
- The axis spans the observations (no space up to "now"), and ticks and hover
  text show real timestamps in the `--tz` timezone. `--gaps` measure
  trading time. `--right`, `--right-unit`, `--from`, `--to`, `--width`,
  `--height`, `--theme`, `--title` and `--unit` work as usual, in PNG and Plotly
  HTML output.
- Limits: one-shot charts only (no `--interactive`, `--serve` or `--controls`),
  in absolute, indexed, log, drawdown, returns, cumulative and delta modes.
  Adding `--right` limits the choice to absolute, log, cumulative and delta.

From Python, build the clock yourself and hand it to `build_figure`:

```python
from termseries.browser import build_figure
from termseries.timeseries.trading import us_clock

clock = us_clock(series, extended_hours=False, bounds=(first, last))
fig = build_figure(series, (4, 1), "7d", time_axis="trading", trading_clock=clock)
x = clock.positions(new_timestamps)  # axis positions for replacement data
```

`bounds` must cover every timestamp you will map later: the clock knows no
closures before its start. `clock.position(window_start, sentinel=True)` gives
a pinned x-range in trading positions (`build_figure(..., xlim=window)` does
this for you).

See [Time ranges](../time-ranges.md) and [Chart modes and gaps](../modes.md).
