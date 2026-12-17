# Yahoo Finance

Fetch stock, cryptocurrency, or index prices:

```sh
termseries yahoo TSLA AAPL
termseries --mode indexed yahoo --last 1y TSLA NVDA
termseries yahoo TSLA --interval 1m --last 1d
```

## Options and sampling

| Option | Description |
|---|---|
| `--last` | Rolling chart range ending now (default: `7d`). Any `<number><unit>`, `max`, or `auto`; `--period` is an alias |
| `--from`, `--to` | Inclusive fixed bounds; `--to` defaults to now |
| `--first` | Data-anchored duration; may change when older history is backfilled |
| `--interval` | Data interval: auto (default), 1m, 5m, 15m, 30m, 60m, 90m, 1d |
| `--extended-hours` | Include [pre-market and after-hours prices](#extended-hours) (intraday only) |
| `--time-axis` | `calendar` (default), or `trading` to [remove closed market hours](#trading-time-axis-one-shot-intraday-charts) |

When `--interval auto` (the default), termseries picks a sensible interval based
on the period duration:

| Period duration | Auto interval |
|-----------------|--------------|
| ≤ 1 day         | 5m           |
| ≤ 7 days        | 15m          |
| > 7 days        | 1d           |

`--last max` and `--first` read the whole listing as daily bars, which can be
tens of thousands of points for an old stock. With an intraday `--interval`,
they exceed the limits below.

For an open-ended range, `--from 6d` selects the same 15m interval as
`--last 6d`. With `--extended-hours`, switching to a period that selects
daily bars in the TUI raises an error. Choose an explicit intraday interval
to keep the same sampling rate across periods.

Yahoo limits intraday history. It serves 1m data 8 days at a time, 5m to 30m and 90m
data for the last 60 days, and 60m data for the last 730 days. Outside those
limits termseries reports Yahoo's error. When `--to` is in the past, `auto`
picks daily data, so pass `--interval` for intraday bars:

```sh
termseries yahoo --from 7d --to 2d --interval 15m AAPL
```

While the market is open, the last point of an intraday chart is the current,
unfinished bar, so its value can still change.

## Extended hours

Charts show regular-session prices by default (09:30–16:00 New York time for
US stocks). Add `--extended-hours` to the `yahoo` command to include pre-market
(04:00–09:30) and after-hours (16:00–20:00) prices. It needs an intraday
interval, and coverage depends on how actively a ticker trades.

`--extended-hours` chooses which prices are shown. `--time-axis` chooses how
time is drawn. They combine freely:

| `yahoo` options | Closed hours | Prices |
|---|---|---|
| none | shown | regular hours |
| `--extended-hours` | shown | regular and extended hours |
| `--time-axis trading` | removed | regular hours |
| `--time-axis trading --extended-hours` | removed | regular and extended hours |

```sh
# Calendar time, regular hours (default)
termseries yahoo --last 2d --interval 5m AAPL

# Calendar time, with pre-market and after-hours prices
termseries yahoo --extended-hours --last 2d --interval 5m AAPL
```

## Trading-time axis (one-shot intraday charts)

Trading time removes nights, weekends and holidays, so that one session follows
directly on the next:

```sh
# Regular hours only
termseries yahoo --time-axis trading --last 5d --interval 15m AAPL

# With pre-market and after-hours prices
termseries yahoo --time-axis trading --extended-hours --last 2d --interval 5m AAPL
```

A past range works too. The axis then runs from the first to the last price
in it, and `--to` in the past needs an explicit `--interval`:

```sh
termseries yahoo --time-axis trading --from 7d --to 2d --interval 15m AAPL
```

Ticks and hover text keep real timestamps, so horizontal distance no longer
represents elapsed clock time. Times are shown in the `--tz` timezone, which
defaults to UTC. For New York time, put the global option before `yahoo`:

```sh
termseries --tz America/New_York yahoo --time-axis trading --last 5d --interval 15m AAPL
```

### Gaps

Lines are connected across missing bars by default. Use the global `--gaps`
option, which goes **before** `yahoo`, to break them:

```sh
termseries --gaps show yahoo --time-axis trading --extended-hours --last 2d --interval 5m IBM
```

`--gaps show` and `--gaps <duration>` measure gaps in trading time: a night or
weekend does not break a line, but bars missing while the market was open do.

### Requirements

- US stocks and ETFs only.
- Select the period with `--last`, or with `--from` and optionally `--to`.
- Use an intraday interval. The default `--last 7d` picks one, but longer
  periods may select daily data, so pass `--interval 5m`, `15m` or `60m`
  within Yahoo's available intraday history.
- Output is a one-shot PNG (file, terminal or pane) or standalone Plotly HTML.

### Not supported

- `--first`, `--to` without `--from`, and `--interval 1d`
- `--interactive`, `--serve`, `--controls` and `--reload`
- The relative, seasonal, ridge, rank and aligned modes
- Other data sources

### When a chart is refused

Termseries removes only closures it can verify. It stops with an error if Yahoo
returns no session schedule, a trading day is missing, regular hours (including
early closes) differ from the US exchange calendar, or tickers report different
schedules. Use the default calendar axis in that case. Missing bars are **not**
treated as market closures, and sparse series are not filled.

### Calendar check

The session times come from Yahoo. Termseries only checks them against the NYSE
calendar, which it takes from the
[`holidays`](https://pypi.org/project/holidays/) package: which days the market
was open, and which were half days. The package has no clock times, so
termseries assumes regular hours of 09:30 to 16:00 New York time, or to 13:00 on
half days.

We chose it over `exchange-calendars`, which has exact times for many exchanges
but also installs pandas and several other packages. When the switch was made,
both gave the same NYSE trading days and half days from 2006 to November 2027.
If the trading-time axis is extended to other exchanges, this choice should be
revisited.

An unscheduled closure, such as a national day of mourning, reaches the calendar
only in a later `holidays` release. Until you upgrade, trading mode refuses
charts that span that day. Newer `holidays` releases need Python 3.11,
so on Python 3.10 such a closure may never arrive.

## Rate limits and access

Yahoo requests share one session per fetch and pause two seconds between
unique tickers. On HTTP 429, termseries retries twice, waiting approximately
30 seconds and then 60 seconds (plus jitter), or longer if Yahoo supplies a
`Retry-After` header. Retry waits are logged. Persistent rate limits stop the
fetch with an actionable error; other HTTP and network errors fail immediately.

Termseries already uses the simple `Mozilla/5.0` User-Agent that worked in
our downloader checks. Splitting a range into more requests does not resolve
an IP/client block, so ranges are fetched in one request per ticker.

See [Browser charts and Python](../browser.md) for fetching Yahoo observations
programmatically and embedding a TSLA/NVDA comparison. Yahoo access requires a
network connection; persistent source throttling cannot be fixed by chart settings.
