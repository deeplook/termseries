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
| Home Assistant | Supply entity IDs such as `sensor.temperature`. Use existing `HASS_SERVER` and `HASS_TOKEN` environment variables. Quote wildcard patterns. Expansion requires a live connection. |
| Obsidian | Append a required field list to the daily-notes directory, as in `Daily:mood,weight`. The top-level Markdown files need dates in their filenames or frontmatter and numeric fields. |

These previews exercise the command syntax without network traffic.

```sh
termseries --no-config --dry-run --mode indexed yahoo --last 1mo AAPL MSFT
termseries --no-config --dry-run polymarket example-market --outcome no --last 7d
termseries --no-config --dry-run hass sensor.temperature --last 7d
```

Replace `example-market` with the user's slug before fetching. Never copy a
token into the command line or treat a successful preview as a live check.
