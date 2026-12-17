# Choosing a chart

| Question | Mode | Check |
| --- | --- | --- |
| What values were measured? | `absolute` | Confirm the units. A label does not convert values. |
| Which series grew faster? | `indexed` | Each series starts at 100. Use `--baseline end` to end at 100 or `--baseline YYYY-MM-DD` for the first finite value on or after that date in `--tz`. A zero baseline is undefined. |
| How far below the peak? | `drawdown` | The peak depends on the selected history. |
| How much changed since the preceding sample? | `delta` or `returns` | Delta is a difference, returns are percentages. Both need two observations. |
| How does A compare with B? | `relative` | Supply exactly two series in the intended order. Check overlapping calendar dates and the display timezone. |
| How did positions change? | `rank` | Verify whether first place should be at the top or bottom. |
| Do recurring patterns match? | `seasonal` or `ridge` | Pick a cycle such as `--cycle year`. Check that the input spans multiple cycles. |
| How did series change around different events? | `aligned` | Provide one `--align SERIES=ISO_TIMESTAMP` per series using exact labels. |

For a full 16:9 slide use `--width 1600 --height 900`. For a chart occupying
half a page, size it to the available space and check the legend. For fluid
HTML layouts omit explicit dimensions. Use PNG when the destination cannot
execute JavaScript.

## Two y-axes

For series with different units or very different scales, check that
`termseries -h` lists `--right`. Repeat `--right SERIES` for each full series
name (such as `sensors.humidity`, not the shortened legend label) assigned to
the right axis. Leave at least one series on the left.
Set the left unit with the source's `--unit` when supported. The right axis
inherits it unless you specify `--right-unit`. These labels never convert
values. Check both scales before comparing changes.

Use `absolute`, `log`, `cumulative` or `delta` with a one-shot PNG or Plotly
chart. Both axes are logarithmic in `log` mode. Dual axes are incompatible
with `--interactive`, `--controls` and `--serve`.
