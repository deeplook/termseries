# Automating termseries

## Discover the installed CLI

```sh
termseries --no-config capabilities --json
termseries --no-config info --json
termseries config --json
```

Each command writes one JSON object to stdout with integer `schema_version`
(currently `1`). Use the process exit code before parsing stdout. Clients
should tolerate additional fields.

- `capabilities` lists the installed version, sources, modes, protocols
  and backends. Check `backends.plotly.available` before requesting HTML.
  Backend availability describes the local installation. It does not test
  credentials, the network or a provider's current data. `mcp.available` tells
  whether the [MCP server](mcp.md) can start.
  `html_panes` tells whether HTML charts can open in a terminal pane.
- `info` reports TTY status, protocol hints, the inferred inline protocol,
  SSH and Docker indicators and terminal pixel width. Unknown dimensions
  and unavailable inline output are JSON null. JSON mode skips active
  terminal probes and omits raw environment values. Run plain
  `termseries info` in a terminal to probe it.
- `config` reports the selected configuration source and the value and
  origin of each recognized setting. For example, `settings.LEGEND.value`
  is a boolean. File paths may be private. See [Configuration](configuration.md).

Use `--no-config` for repeatable results independent of saved preferences.
Global options precede the command. The report flag `--json` follows it.

## Validate before fetching

```sh
termseries --no-config --dry-run --mode indexed yahoo --last 1mo TSLA AAPL
```

A successful dry run prints JSON with `status` set to `dry-run`, the source,
requested items, period, backend, mode, destinations and interaction flags.
It validates CLI options, local paths and named CSV columns. It skips data
fetches, Home Assistant expansion, rendering, clipboard access, browser
launches and file creation. It cannot verify credentials, remote identifiers,
data-dependent mode constraints, available observations or write permissions.

## Export a chart and metadata

From the repository root, with unused output paths, try the offline fixture.

```sh
termseries --no-config --quiet --error-format json --mode indexed --width 800 --height 400 --output indexed.png --metadata indexed.json csv docs/assets/sensors.csv --last max
```

Read the UTF-8 metadata file only after exit code 0. Check `status` for
`success`. The report includes `schema_version`, `backend`, `mode`, `period`,
`series` labels, `output`, `width`, `height` and chart preparation `warnings`.
For indexed charts, dry runs and metadata include `baseline` when it differs
from the default `start`.
PNG dimensions come from the encoded image. HTML dimensions are CSS pixels
when explicitly sized and null for responsive layouts. The output value is
the actual path, `inline`, `pane`, or `-` for stdout. For an HTML chart shown in a
pane, `html` is the path of the saved page.

For [data files](output.md#data-files), `format` is `csv` or `json`, and `backend`,
`width` and `height` are null.

Use a separate metadata file for each one-shot chart. A metadata write
failure can leave a completed chart. Avoid reusing a previous result after
an error. Interactive and server sessions do not have a single final artifact.

## Handle failures

Place `--error-format json` before the source. When an invocation fails,
parse stderr and check `error.kind`, `error.exit_code` and `error.message`.
Usage errors exit with 2. Fetch, rendering and output failures exit with 1.
Treat messages as human-readable diagnostics and branch on the kind or code.
Error messages and reports can include local paths or provider identifiers.

Use `--quiet` or `-q` to suppress progress and success messages. Warnings and
errors remain visible. With `--output -`, stdout carries the chart itself.
Keep stdout and stderr separate and handle PNG output as bytes.

See [Install the termseries skill](skills.md) for coding agent setup.
