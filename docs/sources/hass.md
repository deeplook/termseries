# Home Assistant

The `hass` subcommand connects to a running Home Assistant instance via the
REST API. Set these environment variables:

```bash
export HASS_SERVER=http://homeassistant.local:8123
export HASS_TOKEN=your_long_lived_access_token
```

Create a long-lived access token in HASS under **Profile > Security > Long-Lived
Access Tokens**. The unit label (y-axis) is auto-detected from the entity's
`unit_of_measurement` attribute; use `--unit` to override.

```sh
termseries hass sensor.living_room_temperature --last 3h
termseries --gaps show hass sensor.living_room_temperature --last 7d
termseries -i hass sensor.power_consumption
```

The `hass` subcommand uses the same `--last` syntax and auto-detects the unit
from the entity's attributes. Entity IDs may include glob-style patterns
(`*` matches any run of characters, `?` matches a single character),
expanded against all entities currently known to Home Assistant:

```bash
# Plot every sensor whose ID contains "battery_level"
termseries hass "sensor.*battery_level" --period 7d
```

Quote patterns so your shell doesn't expand them first. The match isn't
anchored to the end, so `sensor.*battery_level` also matches
`sensor.phone_battery_level_2`.

## Two units on one chart

Series in exactly two units, such as temperature in °C and humidity in %, get a
y-axis each, the first series' unit on the left. This works in the absolute,
log, cumulative and delta modes, for one-shot charts, and not when you pass
`--unit`. Use `--axes single` to keep one axis, or `--right` to choose the
series yourself.

```sh
termseries hass sensor.terrace_temperature sensor.terrace_humidity
```

## Older data: long-term statistics

Home Assistant's recorder purges the raw states after `purge_keep_days`, which
defaults to 10, so `--last 3mo` shows only the last ten days. It keeps hourly
statistics of sensors with a state class for good, and its own history panel
draws them in a lighter shade for older periods. Add `--statistics` to plot
those instead of the raw states:

```sh
pip install 'termseries[hass]'   # one-time: reads the websocket API
termseries hass "sensor.*_temperature" --last 6mo --statistics day
termseries hass sensor.outside_temperature --last 90d --statistics hour --statistics-type max
```

- `--statistics hour|day|week|month` sets the size of the buckets. Hourly values
  are the finest Home Assistant keeps; coarser ones average further.
- `--statistics-type mean|min|max|state|sum` picks the value of each bucket
  (default `mean`). Sensors that count, such as energy meters, have no mean:
  use `state` or `sum` for them.
- Only entities with a state class (`measurement`, `total` or
  `total_increasing`) have statistics.
- A mean smooths the spikes inside its bucket; use `--statistics-type min` or
  `max` to see them.
- Statistics need the `websockets` package, which the `hass` extra installs.

## Keeping more raw data

The raw history is limited by the recorder, not by termseries. To keep more of
it, set `purge_keep_days` in `configuration.yaml` and restart Home Assistant:

```yaml
recorder:
  purge_keep_days: 365
```

The setting applies to every entity, so the database grows with it; Home
Assistant needs free disk space of at least the size of the database. Data
already purged does not come back. See the
[recorder documentation](https://www.home-assistant.io/integrations/recorder/).
