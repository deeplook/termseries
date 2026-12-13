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
| `auto` | Use terminal identifiers, then query for graphics support (default) |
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

### Automatic detection and embedded terminals

The demo and individual PNG charts use the same detection rules. Try these
commands in each terminal, including embedded terminals such as Herdr or Rex.

```sh
termseries info
termseries demo
```

With automatic output, termseries first checks terminal identifiers. It uses
Kitty graphics for Kitty and Ghostty, iTerm2 images for iTerm2, and Sixel
for WezTerm, VS Code, foot and mlterm.

If the terminal is unidentified, termseries asks it about graphics support
and waits up to 300 ms per chart. It prefers a positive Kitty reply, then
iTerm2 file support, then Sixel. The query requires a foreground Unix
terminal with stdin and stdout connected to the same TTY and no pending
input. Redirecting output skips inline rendering. With no detected protocol,
automatic output saves a PNG.

`termseries info` shows both environment hints and query results. A terminal
multiplexer may suppress replies even when it can display images. If you have
verified that Kitty graphics work in that terminal, you can bypass detection
for all three demo charts.

```sh
termseries --output inline --protocol kitty demo
```

Use `iterm2` or `sixel` instead for those protocols. With `--output auto`,
a protocol override still requires a recognized terminal or a positive
probe. Even forced inline output requires stdout to be a TTY. To save these
overrides for a particular terminal, see [Configuration](configuration.md).

### Pixel dimensions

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
