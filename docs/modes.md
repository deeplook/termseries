# Chart modes and gaps

Modes apply to every source and both rendering backends. Pass `--mode` before the
source command. Data must have a meaningful baseline and unit for the chosen mode.

| Mode | What it shows |
| --- | --- |
| `absolute` | Original values (default) |
| `indexed` | Values rebased to 100 at the start (default), end or a reference date |
| `log` | Original values on a logarithmic y-axis |
| `drawdown` | Percentage change from the running peak |
| `returns` | Percentage change from the preceding observation |
| `relative` | Ratio of exactly two series, joined by display-timezone calendar date |
| `cumulative` | Running sum of values |
| `delta` | Difference from the preceding observation |
| `seasonal` | Cycles overlaid on a shared reference window |
| `rank` | Competition rank over time, highest value first; ties share alternating colored segments |
| `aligned` | Series re-anchored to individual event timestamps |
| `ridge` | Peak-normalized value distributions stacked by period |

The CSV examples use the temperature column in [sensors.csv](assets/sensors.csv).

```sh
termseries --mode indexed yahoo --last 1y TSLA NVDA
termseries --mode drawdown yahoo --last 1y TSLA
termseries --mode cumulative csv sensors.csv:temp --last auto
termseries --mode relative yahoo --last 1y AAPL MSFT
```

Indexed series default to their own first observations. Use `--baseline end`
for each last observation or `--baseline YYYY-MM-DD` for the first finite
observation on or after that calendar date in `--tz`. See
[Choosing a chart mode](choosing-a-mode.md) for examples and baseline errors.

Returns and delta require at least two observations in a series. A zero
previous value leaves a gap in returns. Relative mode takes the last observation
of each shared calendar day in the display timezone, even for intraday input.
A zero denominator leaves a gap. Log charts require positive values.
Both renderers report an error if no finite values remain after transforming
the entire chart. A series with no usable values can still appear alongside
a valid series.
See [Seasonal overlays](seasonal.md) for cycle
selection and [Browser charts](browser.md) for renderer details.

## Two y-axes

Series with different units, or with the same unit at very different scales,
can share one chart with a second y-axis on the right. Pass `--right` for each
series that should use it, by its full series name (the one in the error message
if it is not found), and `--right-unit` for its unit label. Without `--right-unit` both axes show the source's unit.

```sh
termseries --right sensors.humidity --right-unit % csv sensors.csv --last auto --unit °C
termseries --right ETH-USD yahoo --last 1y BTC-USD ETH-USD
```

The first chart shows temperature in °C on the left and humidity in % on the
right. The second compares two prices in USD whose scales differ.

- Units label the axes; values are never converted.
- Home Assistant series in exactly two units, such as °C and %, get an axis each
  without `--right`: the first series' unit is on the left. This applies to the
  absolute, log, cumulative and delta modes in one-shot charts, and not when
  you pass `--unit`. `--axes single` turns it off, and `--right` overrides it.
  With more than two units everything shares one axis.
- Each axis has its own legend, placed where it covers the least data. Use
  `--legend-loc` and `--right-legend-loc` to fix a legend in a corner of the
  plot, or put both under it with `below`. A legend you fix stays where it is,
  and the other one avoids it.

```sh
termseries --right sensors.humidity --right-unit % --legend-loc upper-left --right-legend-loc upper-right csv sensors.csv --last auto --unit °C
```
- Right-hand series keep their place in the color cycle. Each axis has its own
  legend, titled with that axis's unit, the left one on the left and the right
  one on the right. Each goes to the spot along its own side, from the edge
  inwards, where it covers the least data. If every spot covers data, both legends move below
  the plot (PNG) or into a row above it (Plotly). Below the plot, each legend
  runs in one row when both fit across the width, and wraps to more rows if not. Plotly judges this from an
  estimate of the legend size, so a much smaller or larger window can differ.
- Legends drop any prefix shared by all series, such as `sensors.` in
  `sensors.temp` and `sensors.humidity`. The title shows it instead, as
  `sensors.*`, and Plotly hover text keeps the full name.
- Each axis scales to its own series. In `log` mode both axes are logarithmic.
- A second axis needs a unit, so it is available in the `absolute`, `log`,
  `cumulative` and `delta` modes only. The other modes plot percentages, ranks
  or ratios, which already share one scale.
- It works for one-shot PNG and Plotly charts, but not with `--interactive`,
  `--controls` or `--serve`.
- At least one series stays on the left axis. Naming an unknown series is an
  error that lists the available names.

## Missing observations

`--gaps connect` (default) does not insert temporal line breaks. `--gaps show`
detects missing intervals and breaks the line while preserving elapsed time:

```sh
termseries --gaps show hass sensor.temperature --last 7d
termseries --gaps 1h csv sensors.csv:temp --last auto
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
termseries --mode aligned --aligned-values raw csv sensors.csv:temp --last auto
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

## Rank comparisons

```sh
termseries --mode rank yahoo TSLA NVDA AAPL --last 1y
```

Rank mode compares **original values in comparable units**, with rank 1 at the
top. Higher values rank first. Exact ties use competition ranks (`1, 1, 3`),
not arbitrary winners. `--line-style linear` (the default) draws sloped connections. Use
`--line-style step-post` to hold each rank until the next observation, or
`step-pre` / `step-mid` to place transitions at the start / midpoint. Slopes are
visual connections, not interpolated rank observations.

Tied series stay exactly on their integer rank. Shared horizontal segments
alternate the tied series' colors, with six color cycles per observation interval.
Identical vertical transitions also alternate colors. Distinct open marker shapes
identify series at observations, and browser hover reports true ranks. Colors and
marker shapes follow input order. No vertical rank offsets are used. Dense data
or very large tie groups may need a larger output image.

Ranks are calculated at exact timestamps across available finite observations.
Absent and nonfinite observations break that series' line; values are never
forward-filled or interpolated. The population may change when series are missing,
so a rank change can reflect availability rather than a change in value. At least
two series and one timestamp with two finite observations are required. Duplicate
timestamps within a series use the last observation. Terminal, TUI, and Plotly
rendering are supported.

`--rank-ties dashed|curved` selects the treatment of shared rank connections
(default `dashed`). `curved` fans the series into close parallel curves between
observations, rejoining at the exact rank points. The total spread is 0.24 rank
units, independent of the number of tied series. Vertical shared step transitions
fan sideways in time instead. These small offsets are visual separation, not
changes to the underlying rank. Works with all `--line-style` settings.

```sh
termseries --mode rank --rank-ties curved --line-style linear yahoo TSLA NVDA AAPL --last 1y
```

`--rank-one top|bottom` places rank 1 at the top (default) or bottom of the
chart. It changes only axis orientation, preserving rankings and tie handling.
Requires `--mode rank`.

Rank charts keep rank and time labels visible, with subtle horizontal guides at
each integer rank and no enclosing axis borders.

Browser hover labels curves as connections between observations, rather than
reporting their fractional drawing positions as ranks. Hover at observation
markers for exact integer ranks; unified hover makes tied series inspectable.

Aligned charts expose each series’ event timestamp and, for indexed values, the
actual baseline observation timestamp in browser hover details, using UTC.
PNG legends show only series names to keep aligned charts compact. The indexed
y-axis is labeled “baseline = 100” because the event may fall between samples.

Rank charts split partially overlapping vertical transitions into shared
sections before applying alternating colors or curved separation.

Ridge colors stay consistent for each source series across periods. Period rows
are ordered chronologically across series; curve labels include `n=`, the number
of finite observations (or valid changes) used in that density. Browser hover
includes this count in the curve name. Peak normalization still compares shape,
not sample count.

Ridge duration cycles (such as `10d` or `90d`) use the earliest timestamp in
the selected data across all series as a shared origin. Chunk numbers therefore
refer to the same windows across series, including when their start dates differ.
Year, quarter, and Monday-aligned weekly cycles retain calendar boundaries.
