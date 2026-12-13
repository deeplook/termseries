# Polymarket

Plot the price history for a prediction-market outcome:

```sh
termseries polymarket will-phoenix-suns-win-the-2027-nba-finals
termseries polymarket will-phoenix-suns-win-the-2027-nba-finals --outcome no --last 30d
```

Market availability and history depend on the source. Use a currently available
market identifier when reproducing these examples.

## Options and sampling

| Option | Description |
|---|---|
| `--outcome` | Outcome label to chart, usually `yes` or `no` for binary markets (default: `yes`) |
| `--interval` | Aggregation interval: `auto` (default), `max`, `all`, `1m`, `1h`, `6h`, `1d`, `1w` |
| `--fidelity` | Requested spacing in minutes (default: `1`). Weekly requests use at least 5 minutes and monthly requests at least 10 minutes. |

For `max` and `all`, the default lets Polymarket select the resolution.
For custom spacing, termseries uses at least 12 hours on these windows
to avoid losing older data.

When `--interval auto` (the default), termseries picks a sensible interval based
on the period duration:

| Period duration | Auto interval |
|-----------------|--------------|
| ≤ 6 hours        | 1m           |
| ≤ 3 days         | 1h           |
| ≤ 30 days        | 6h           |
| ≤ 180 days       | 1d           |
| > 180 days       | 1w           |
