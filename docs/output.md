# Output

## Matplotlib PNG output

Use `--output` to control where the rendered PNG goes:

| Value | Behaviour |
|---|---|
| *(omitted)* or `auto` | Inline display if the terminal supports it; otherwise write an auto-named file |
| `inline` | Force inline display; warn and fall back to file if no protocol detected |
| `-` | Write raw PNG bytes to stdout (no terminal escape sequences — useful for piping) |
| `path/to/file.png` | Write to the named file |

```
termseries --output chart.png yahoo TSLA
termseries --output - yahoo TSLA | display   # pipe to ImageMagick
termseries --output inline yahoo TSLA
```

Use `--protocol` to override which inline graphics protocol is used (default: `auto`):

| Value | Protocol |
|---|---|
| `auto` | Auto-detect from terminal environment (default) |
| `kitty` | Kitty Terminal Graphics Protocol |
| `iterm2` | iTerm2 OSC 1337 Inline Images Protocol |
| `sixel` | Sixel graphics |

This is especially useful inside tmux or other multiplexers where terminal detection can fail:

```
termseries --output inline --protocol iterm2 yahoo TSLA
```

One-shot plots default to a 4:1 aspect ratio rather than the terminal's aspect
ratio. Use `--ratio fit` to size a PNG to the current terminal's columns, rows,
and cell pixel dimensions, leaving one row for the shell prompt:

```sh
termseries --ratio fit yahoo AAPL
```

This also applies when saving the PNG to a file. Explicit `--width` or `--height`
takes precedence over terminal fitting. The interactive TUI (`-i`) defaults to
`fit` and resizes its chart when the window changes; a one-shot plot uses the
window dimensions at rendering time.

### Embedded terminals: Herdr and Rex

Normal inline output recognizes terminals through environment variables such as
`TERM`, `TERM_PROGRAM`, and iTerm2 markers. It does not actively query image
protocol support; the `termseries info` command runs those additional probes.
An embedded terminal can render images while exposing only a generic environment
(for example, `TERM=xterm-256color`), so automatic detection can fall back to a
PNG file. Running inside iTerm2 does not necessarily mean an embedded terminal
exposes iTerm2's identity or graphics protocol.

If Kitty graphics work in your Herdr or Rex terminal, select both inline output
and the protocol explicitly:

```sh
uv run termseries --output inline --protocol kitty yahoo TSLA
```

Both flags matter: `--output inline` requests inline display even in an
unrecognized terminal; `--protocol kitty` selects the image encoding. With the
default `--output auto`, an explicit protocol alone still requires a recognized
terminal. Inline output also requires stdout to be a TTY, including when a
protocol is forced.

Use `uv run termseries info` in each terminal to compare its environment and
protocol probe results. Missing probe replies can also reflect an intermediary
that does not forward terminal queries, rather than an inability to show images.
You can persist `OUTPUT=inline` and `PROTOCOL=kitty` using the config files
listed in [Configuration](configuration.md); use these overrides only in
terminals known to support the selected protocol.

Set output dimensions in pixels with `--width` and `--height`. If you provide
only one dimension, the CLI infers the other using `--ratio` (4:1 by default).
If you provide both, they define the size; when `--ratio` is also explicit,
the dimensions must match it. These options apply to one-shot PNG and HTML output;
the interactive TUI sizes charts to the terminal instead.

```sh
termseries --width 1920 --height 1080 --output chart.png yahoo TSLA AAPL MSFT
```

Both options can be persisted in `termseries.env`:

```ini
# termseries.env
OUTPUT=inline
PROTOCOL=kitty
```

Precedence (highest to lowest): CLI flag → config file → auto-detection.

## Plotly HTML output

`--backend plotly` writes self-contained HTML. `--output auto` saves an automatically
named `.html` file; `--output report.html` writes an explicit path; `--output -`
writes UTF-8 HTML to stdout. `--open` opens a saved file. `--html-fragment` exports
markup and scripts for an existing document. `--ratio fill` makes the chart cover the
whole browser viewport (or, with `--html-fragment`, its container). Inline PNG protocols and clipboard
copy are not supported by this backend.

For Plotly HTML, `--width` and `--height` set the chart's CSS pixel dimensions.
If only one is provided, the other is inferred using `--ratio`.

See [Browser charts and Python](browser.md) for embedding, size/theme settings,
and the distinction between browser snapshots and the live terminal UI.
