# Choosing a chart mode

What do you want to compare? The same observations can tell you how much two
series grew, where they stood relative to their final values, or how they
behaved around a particular day. The difference is which value you call 100.

## Indexed charts

Suppose you recorded these prices over three days. A rose from 80 to 100.
B fell from 240 to 200. B still costs twice as much as A at the end.

| Day | A | B | A, start = 100 | B, start = 100 | A, end = 100 | B, end = 100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Monday | 80 | 240 | 100 | 100 | 80 | 120 |
| Tuesday | 90 | 220 | 112.5 | 91.7 | 90 | 110 |
| Wednesday | 100 | 200 | 125 | 83.3 | 100 | 100 |

Termseries calculates each point as **100 × value / baseline**. Each series
has its own baseline. The dates stay in place.

### How much did each series change?

Choose **Indexed (start)**, the default for `--mode indexed`. Read the chart
from the common starting point. On Wednesday, A has gained 25% and B has lost
about 16.7%. Subtract 100 from an index level to get the percentage change
from the reference value.

![A and B start at 100. A rises to 125 while B falls to 83.3.](assets/indexed-start.png)

### Where did each series stand relative to its final value?

Choose **Indexed (end)**. On Monday, A was 20% below its Wednesday price
and B was 20% above its Wednesday price. Both finish at 100 by construction.
Their meeting on the chart tells you nothing about whether the original
prices converged.

![A starts at 80 and B at 120. Both end at 100.](assets/indexed-end.png)

This view works well for comparing earlier exchange rates with today's rates
or seeing how sensors approached their individual steady readings. Check
whether the final reading is representative. A spike or an unfinished market
bar changes the scale of the entire line.

**Why does a doubling start at 50?** A rise from 50 to 100 is a 100% gain
measured from 50. Looking back from 100, the earlier value was 50% lower.
Changing the denominator changes the percentage.

### What happened around a particular day?

Use `--baseline 2026-01-06` to put Tuesday at 100. Monday and Wednesday
remain visible. If a scheduled change affected several systems on the same
day, this lets you compare the days before and after it on a calendar axis.

Termseries uses the first finite observation on or after the requested day
in the display timezone (`--tz`, default UTC). For a weekend, a stock might
use Monday's first bar while a sensor uses Saturday's first reading. There
is no interpolation. For events on different dates, use
[aligned mode](modes.md#event-aligned-comparisons) to compare elapsed time
since each event.

### Try all three views

Download [baselines.csv](assets/baselines.csv) and run these commands in
the directory containing the file.

```sh
termseries --no-config --mode indexed --output start.png csv baselines.csv --from 2026-01-05 --to 2026-01-07T00:00:00Z
termseries --no-config --mode indexed --baseline end --output end.png csv baselines.csv --from 2026-01-05 --to 2026-01-07T00:00:00Z
termseries --no-config --mode indexed --baseline 2026-01-06 --output tuesday.png csv baselines.csv --from 2026-01-05 --to 2026-01-07T00:00:00Z
```

The [TUI](tui.md) and [Plotly controls](browser-controls.md) offer both
endpoint choices. Launch with a reference date to keep it in the menu too.

### What can change the result?

- **Window and sampling.** Termseries picks each baseline after filtering.
  Start and end mean the first and last observations in each series, which
  can fall on different dates. New data can move an end baseline. Zooming
  a Plotly chart leaves the calculation unchanged.
- **Missing or zero values.** An end or date baseline must exist, be finite
  and be nonzero for every series. A zero on the selected day causes an
  error even if a later reading is positive. With the default start baseline,
  an invalid series stays blank if another series can still be drawn.
- **Units.** Indexing works best when ratios have a physical meaning.
  For example, 20 °C is not twice as hot as 10 °C. For a change in degrees
  between adjacent readings, use `delta`.

## Other questions

| Question | Mode |
| --- | --- |
| What were the actual prices? | `absolute` |
| How much did each value change since the preceding sample? | `delta` in original units or `returns` in percent |
| How far below its previous peak was each series? | `drawdown` |
| How did A compare with B on the same day? | `relative` for the ratio A/B |
| Which series led at each observation? | [Rank](modes.md#rank-comparisons) |
| Does the same pattern recur every year? | [Seasonal overlays](seasonal.md) |

See [Chart modes and gaps](modes.md) for all modes and their options.
