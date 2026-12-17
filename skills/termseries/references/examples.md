# Offline chart examples

Save this sample as `sensors.csv` in an empty directory or substitute the
user's input and adjust the time bounds to match. The sample records inside and outside temperatures in °C and relative humidity in percent.

```csv
timestamp,inside,outside,humidity
2026-01-01T00:00:00Z,20,10,50
2026-01-02T00:00:00Z,21,12,55
2026-01-03T00:00:00Z,19,14,48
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
termseries --no-config --quiet --error-format json --backend plotly --controls --output readings.html --metadata readings.json csv sensors.csv:inside,outside --from 2026-01-01T00:00:00Z --to 2026-01-03T00:00:00Z
```

Check both sensor labels and the controls locally. Responsive HTML reports
null pixel dimensions. The file embeds the observations, so treat it as
sensitive whenever the underlying data is sensitive.

## Temperature and humidity on separate axes

```sh
termseries --no-config --right sensors.humidity --right-unit % --output climate.png csv sensors.csv:inside,humidity --last auto --unit °C
```

Check that the left axis shows °C and the right axis shows %. Each axis has its
own legend, titled with its unit, and the humidity series is in the right one.

## Compare two floating charts in Rex

Run both commands from the same Rex block. The first chart shows readings
in °C. The second keeps the first visible and compares changes indexed to 100.

```sh
termseries --no-config --floating csv sensors.csv:inside,outside --last auto --unit °C
termseries --no-config --floating --new-pane --mode indexed csv sensors.csv:inside,outside --last auto
```
