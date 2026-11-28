# Chart modes and gaps

Modes apply to every source and both rendering backends. Pass `--mode` before the
source command. Data must have a meaningful baseline and unit for the chosen mode.

| Mode | What it shows |
| --- | --- |
| `absolute` | Original values (default) |
| `indexed` | Values rebased to 100 at each series' first observation |
| `log` | Original values on a logarithmic y-axis |
| `drawdown` | Percentage change from the running peak |
| `returns` | Percentage change from the preceding observation |
| `relative` | Ratio of exactly two series, joined by display-timezone calendar date |
| `cumulative` | Running sum of values |
| `delta` | Difference from the preceding observation |
| `seasonal` | Cycles overlaid on a shared reference window |
| `aligned` | Series re-anchored to individual event timestamps |
| `ridge` | Peak-normalized value distributions stacked by period |

```sh
termseries --mode indexed yahoo --last 1y TSLA NVDA
termseries --mode drawdown yahoo --last 1y TSLA
termseries --mode cumulative csv readings.csv --last auto
termseries --mode relative yahoo --last 1y AAPL MSFT
```

Indexed series use their own first returned observations; these may not share the
same timestamp. A zero or missing indexed baseline cannot produce meaningful
indexed values. Relative mode uses a daily join even for intraday input. Log
charts require positive values. See [Seasonal overlays](seasonal.md) for cycle
selection and [Browser charts](browser.md) for renderer details.

## Missing observations

`--gaps connect` (default) does not insert temporal line breaks. `--gaps show`
detects missing intervals and breaks the line while preserving elapsed time:

```sh
termseries --gaps show hass sensor.temperature --last 7d
termseries --gaps 1h csv readings.csv --last auto
```

Detection requires at least three points. Intervals must exceed 1.5 times the
median positive interval. A duration such as `1h` adds another requirement: the
interval must exceed that duration too. The duration does not replace the cadence
rule. Both comparisons are strict; duplicate timestamps are ignored when estimating
cadence.

A NaN sentinel breaks the line; no zero fill, interpolation or compression of
weekends/market closures is implied. Invalid mathematical results remain missing
even with `connect`. Existing returns and delta calculations can propagate a gap
to an adjacent value because gap insertion precedes those transforms.

## Line styles

`--line-style` accepts `linear`, `step-pre`, `step-post`, and `step-mid`. Steps are
useful for discrete states such as sleep stages or thermostat settings. Compare
actual output in the [renderer gallery](gallery.md).

## Ridge distributions

Ridge mode compares value distributions across periods:

```sh
termseries --mode ridge --cycle year yahoo TSLA --last 5y
termseries --mode ridge --cycle quarter --ridge-values returns --ridge-layout overlay yahoo TSLA NVDA --last 2y
```

`--ridge-values raw|returns|delta` selects raw observations (default), percentage
changes, or absolute changes between consecutive observations. Changes are computed
before splitting into periods; missing values break adjacency and returns with a
zero denominator are omitted.

`--ridge-layout stacked|overlay` gives each series-period pair a separate row
(default), or overlays series within each period. `--cycle` accepts the same
values as seasonal mode and defaults to `year`. Both ridge options require
`--mode ridge`. Terminal, TUI, and Plotly rendering are supported.

Curves use Gaussian kernel density estimates on a shared value axis, with each
curve normalized to its own peak. Heights compare shapes, not sample counts or
probability density magnitudes. Partial periods and singleton groups are kept;
constant groups use a small fallback bandwidth. Each observation has equal weight.

## Event-aligned comparisons

`--mode aligned` gives each series its own day zero. With no `--align` options,
this is the first finite observation in the selected data range. Values default
to an index of 100 at that observation:

```sh
termseries --mode aligned yahoo TSLA NVDA --last 5y
termseries --mode aligned --align TSLA=2010-06-29 --align NVDA=1999-01-22 yahoo TSLA NVDA --last max
termseries --mode aligned --aligned-values raw csv readings.csv --last auto
```

`--aligned-values raw|indexed` selects original units or event-indexed values
(default `indexed`). Repeat `--align SERIES=TIMESTAMP` for every plotted series
when supplying explicit events. Names must match the data series keys exactly;
unknown, duplicate, or incomplete mappings are rejected. Naive timestamps use
`--tz`; date-only timestamps mean midnight. Events do not change the fetched time
range, so request a range that includes the desired observations.

The x-axis automatically selects seconds, minutes, hours, days, weeks, months,
or years from the combined elapsed range, including zero. Negative values show
observations before the event. Thresholds are 2 minutes, 2 hours, 2 days, 14 days,
60 days, and 2 years respectively. Months use 365.2425/12 days and years use
365.2425 days (Gregorian averages), preserving a linear UTC elapsed-time axis. Indexed values use the first finite observation at or after the
event as 100, with no interpolation. A zero baseline or absence of a finite
observation at or after the event produces an error; raw mode has no baseline
requirement. Missing values remain gaps. Automatic starts are recomputed when the
selected range changes. Terminal, TUI, and Plotly charts support aligned mode;
`--align` and `--aligned-values` apply only to this mode.
