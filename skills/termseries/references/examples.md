# Offline export examples

Save this sample as `sensors.csv` in an empty directory or substitute the
user's input and adjust the time bounds to match. These example columns represent two sensors in the same units.

```csv
timestamp,inside,outside
2026-01-01T00:00:00Z,20,10
2026-01-02T00:00:00Z,21,12
2026-01-03T00:00:00Z,19,14
```

## PNG for a presentation

```sh
termseries --no-config --dry-run --mode indexed csv sensors.csv:inside,outside --from 2026-01-01T00:00:00Z --to 2026-01-03T00:00:00Z
termseries --no-config --quiet --error-format json --mode indexed --title "Sensor readings (Jan 1–3, 2026)" --width 1600 --height 900 --output growth.png --metadata growth.json csv sensors.csv:inside,outside --from 2026-01-01T00:00:00Z --to 2026-01-03T00:00:00Z
```

Expect a 1600 × 900 image with two series starting at 100. The final indexed
values are 95 and 140. Use absolute mode to show the original measurements.

## Standalone HTML with controls

When the browser backend is available, export a self-contained page.

```sh
termseries --no-config --quiet --error-format json --backend plotly --controls --output readings.html --metadata readings.json csv sensors.csv --from 2026-01-01T00:00:00Z --to 2026-01-03T00:00:00Z
```

Check both sensor labels and the controls locally. Responsive HTML reports
null pixel dimensions. The file embeds the observations, so treat it as
sensitive whenever the underlying data is sensitive.
