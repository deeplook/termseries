# Configuration

## Source environment variables

| Variable | Effect |
|---|---|
| `HASS_SERVER` | Home Assistant base URL (e.g. `http://ha.local:8123`) |
| `HASS_TOKEN` | Home Assistant long-lived access token |

## Chart preferences

Run `termseries config` to see the selected file, the effective value of each
supported preference and its origin (`CLI`, `file` or `default`). This command
does not fetch data or render a chart. It only lists the settings below.
A value of `auto` means detection happens when the chart is rendered.

For example, to request inline graphics in Kitty, save these lines in
`~/.config/termseries/termseries.env` (create the directory if needed).

```dotenv
OUTPUT=inline
PROTOCOL=kitty
THEME=dark
```

See the [commented template](assets/termseries.env.example) for all settings.

## File selection and overrides

By default, termseries uses the first file it finds. It never merges files.

1. `.termseries.env` in the current working directory
2. `~/.config/termseries/termseries.env` in your home directory

Use `--config PATH` to select one file explicitly or `--no-config` to skip
both files. These options are mutually exclusive. Put global options before
the command. Explicit flags override saved values, including when you specify
a built-in default.

```sh
termseries config
termseries --no-config config
termseries --config ./presentation.env config
termseries --theme light --legend yahoo TSLA
termseries --no-config --backend plotly --output chart.html yahoo TSLA
```

The last example bypasses the Kitty settings because Plotly cannot use
inline terminal output. To keep the other preferences, pass
`--protocol auto --output chart.html` with `--backend plotly` instead.

## Supported settings

| File key | CLI flag | Accepted values | Built-in default |
|---|---|---|---|
| `BACKEND` | `--backend` | `matplotlib`, `plotly` | `matplotlib` |
| `RATIO` | `--ratio` | `W:H`, `fit`, `fill` (Plotly only) | `4:1`, `fit` in the TUI, inferred with pixel dimensions |
| `COLORS` | `--colors` | `tab10`, `tab20`, `Set1`, `Set2`, `Dark2`, `Accent`, `Pastel1` | `tab10` |
| `LINE_STYLE` | `--line-style` | `linear`, `step-pre`, `step-post`, `step-mid` | `linear` |
| `LEGEND` | `--legend`, `--no-legend` | `true` or `false`, `yes` or `no`, `on` or `off`, `1` or `0` | `true` |
| `TZ` | `--tz` | `UTC`, `local` or an IANA name such as `Europe/Berlin` | `UTC` |
| `THEME` | `--theme` | `dark`, `light`, `auto` | `auto` |
| `OUTPUT` | `--output` | `auto`, `inline`, `pane`, `-` for stdout or a file path | `auto` |
| `PANE` | `--pane` | `auto`, `rex`, `herdr`, `iterm2` | `auto` |
| `SPLIT` | `--split` | `below`, `right`, `above`, `left` | `below` |
| `PANE_SIZE` | `--pane-size` | Percentage of the originating pane, 1–99 | `50` |
| `NEW_PANE` | `--new-pane`, `--reuse-pane` | `true` or `false` | `false` |
| `PROTOCOL` | `--protocol` | `auto`, `kitty`, `iterm2`, `sixel` | `auto` |

Keys are case-insensitive. Use the spelling shown for color cycles.
Unknown keys are ignored. Invalid preference values produce a warning and
fall back to the built-in default for that setting. Incompatible combinations
can still prevent rendering. See [Output](output.md) for backend constraints.

With `THEME=auto`, Matplotlib detects the terminal background and Plotly
follows the browser color preference. Source credentials remain separate
environment variables and are unaffected by `--no-config`.
