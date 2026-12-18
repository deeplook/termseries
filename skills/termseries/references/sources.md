# Source selection

Use a recent window such as `--last 30d` for current observations.
For a historical CSV, use `--from` and `--to` with the first and last
timestamps to frame the observations when the user wants the whole sample.
`--last max` extends the axis to now and can compress older data. Specify the global `--tz`
when calendar dates depend on a local timezone.

| Source | Input and checks |
| --- | --- |
| CSV | Put timestamps first. Select numeric columns with `sensors.csv:temp,humidity` or omit the suffix to plot all value columns in a wide file. Quote paths containing spaces. |
| Yahoo Finance | Supply one or more ticker symbols. Check the requested interval against the available history. |
| Polymarket | Use the market slug and verify the outcome. The default is Yes. Use `--outcome no` for the other side of a binary market. Describe the data as outcome prices. |
| Home Assistant | Supply entity IDs such as `sensor.temperature`. Raw history is purged after 10 days by default; `--statistics day` plots older long-term statistics and needs the `hass` extra. Use existing `HASS_SERVER` and `HASS_TOKEN` environment variables. Quote wildcard patterns. Expansion requires a live connection. |
| Obsidian | Append a required field list to the daily-notes directory, as in `Daily:mood,weight`. The top-level Markdown files need dates in their filenames or frontmatter and numeric fields. |

These previews exercise the command syntax without network traffic.

```sh
termseries --no-config --dry-run --mode indexed yahoo --last 1mo AAPL MSFT
termseries --no-config --dry-run polymarket example-market --outcome no --last 7d
termseries --no-config --dry-run hass sensor.temperature --last 7d
```

Replace `example-market` with the user's slug before fetching. Never copy a
token into the command line or treat a successful preview as a live check.

## Yahoo intraday limits

Yahoo serves 1m data 8 days at a time, 5m to 30m and 90m data for the last 60 days and
60m data for the last 730 days. A `--to` in the past makes `auto` pick daily
bars, so pass `--interval` when the user wants intraday data. If the requested
dates exceed a limit, say so and ask before choosing a coarser interval or
different dates.

```sh
termseries --no-config --dry-run yahoo --from 7d --to 2d --interval 15m AAPL
```

## Extended hours and trading time for Yahoo and CSV

Yahoo charts show regular-session prices and calendar time by default. Both
options below go after `yahoo`. If `termseries yahoo -h` does not list them,
the installed version is too old.

- `--extended-hours` adds pre-market and after-hours prices. Use it when the
  user asks for them. It needs an intraday interval.
- `--time-axis trading` removes nights, weekends and holidays. Use it when the
  user wants sessions side by side. It needs US stocks or ETFs, `--last` or
  `--from` (with optional `--to`), an intraday `--interval` and a one-shot PNG or standalone HTML. It does not work
  with `--interactive`, `--serve`, `--controls`, `--reload`, or the relative,
  seasonal, ridge, rank and aligned modes.

- `csv --time-axis trading --market us` does the same for a US-market CSV
  (stocks, ETFs, indices), with the NYSE calendar instead of Yahoo's schedule;
  add `--extended-hours` when the file holds pre-market and after-hours bars.
  Every value must lie inside the sessions, or the command stops and names the
  offending series and time. Same limits as the Yahoo mode (one-shot only).

```sh
termseries --no-config --dry-run yahoo --from 6d --time-axis trading --extended-hours AAPL
termseries --no-config --dry-run yahoo --extended-hours --last 2d --interval 5m AAPL
termseries --no-config --dry-run --tz America/New_York yahoo --time-axis trading --last 5d --interval 15m AAPL
```

Times are shown in UTC unless the global `--tz` is set. While the market is
open, the last intraday value is an unfinished bar, so report it as such. Lines
connect across missing bars; the global `--gaps show` breaks them.

If a trading-time chart is refused, report the reason. Ask before falling back
to the calendar axis.
