# MCP server

`termseries mcp` gives coding agents and other
[MCP](https://modelcontextprotocol.io/) clients three typed tools, so that they
do not have to assemble commands.

| Tool | Does | Returns |
| --- | --- | --- |
| `fetch` | Gets one ticker, market, file, sensor or notes folder | A reference, statistics and observations |
| `plot` | Draws references in one PNG | The path of the chart and a short summary |
| `compare` | Relates 2 to 10 series to each other | Correlation, ratio and spread per pair |

## Set it up

```bash
uv tool install 'termseries[mcp]'
```

For Claude Code, run this in your project:

```bash
claude mcp add termseries -- termseries mcp
```

Other clients take a configuration like this:

```json
{
  "mcpServers": {
    "termseries": {
      "command": "termseries",
      "args": ["mcp", "--root", "/path/to/project/.termseries"]
    }
  }
}
```

The client starts the server and talks to it on stdin and stdout. The server
does not listen on the network. Home Assistant credentials are read from the
environment as for [`termseries hass`](sources/hass.md), so the client has to
pass them on.

The server can read every CSV file and notes folder that your user account can.

## Fetch once, then plot and compare

An agent asked how two stocks compare would call:

1. `fetch` with `source: yahoo`, `item: TSLA`, `last: 1y`, and again for `AAPL`.
2. `plot` with both references and `mode: indexed`.
3. `compare` with both references.

`plot` and `compare` never fetch. They work on the stored observations.

The same arguments always give the same reference and the same chart path. A
later `plot` of the same request replaces the file. Yahoo and Polymarket data
are fetched again after 5 minutes and Home Assistant data after 1 minute, or at
once with `refresh`. Local files are read each time.

`fetch` returns up to 500 evenly spaced observations per series. `max_points`
changes that. Statistics, charts and comparisons always use all of them.

## How `compare` aligns series

Each series is reduced to the last value per bucket, and only buckets that every
series has are kept. Buckets are as wide as the coarsest typical spacing unless
you set `resample`. For stocks and data from another time zone, check
`observations` in the result.

- `correlation` is Pearson's correlation of the values. Two series that both
  rise correlate even if they are unrelated.
- `correlation_of_changes` uses the steps between observations, which avoids
  that. The steps are percentages if all values are positive, and differences
  otherwise, as `changes` says.
- `ratio` is the first series divided by the second, `spread` the first minus
  the second.

Numbers that are undefined, such as a ratio to zero, are null, and `notes` gives
the reason.

`compare` gives a few numbers to accompany a chart. It is not meant to grow into
a statistics tool. For further analysis, use pandas or similar on the source data.

## Files

Everything is stored in `.termseries/` in the directory where the server starts,
or in `--root`:

```text
.termseries/
  .gitignore
  series/yahoo/TSLA-1a2b3c4d5e.json
  charts/TSLA-AAPL_indexed_5e4d3c2b1a.png
```

A directory that the server creates is readable only by you and ignored by git.
Nothing is removed automatically. You can delete the directory at any time, after
which agents have to fetch again.

HTML charts, terminal panes, Home Assistant statistics and the trading-time axis
are available on the [command line](cli.md) only.
