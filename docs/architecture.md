# How a chart reaches the screen

Start with a local chart that exercises both series in the checked-in fixture.
Run this from the checkout root after installing the development environment.
Choose an unused output path.

```sh
uv run --no-sync termseries --no-config --mode indexed --output indexed.png csv docs/assets/sensors.csv --last max
```

The first observations are 20.5 for temperature and 50 for humidity.
In indexed mode both series start at 100. At the second timestamp their
values are about 102.44 and 110. These numbers give you a quick way to
distinguish a calculation problem from a drawing problem.

## Follow that command

All paths below are relative to `src/termseries/`.

1. **Parse flags.** The console script and `python -m termseries` enter
   `__main__.py`. The Typer app in `cli/app.py` registers the global callback
   and source commands. `cli/options.py` resolves preferences and validates
   option combinations before placing a frozen `CliConfig` on the context.
2. **Bind the source.** `cli/commands/csv.py` binds source options to
   `fetch_csv_series` in `sources/csv.py`. The common pipeline receives a
   callable that accepts items and a period. Each named series is a list of
   timestamp and float pairs, defined as `TimeSeries` in `types.py`.
3. **Choose a destination.** `cli/pipeline.py` dispatches to the live viewer,
   interactive app or one-shot renderer. In this example it fetches once.
   `timeseries/windows.py` (`filtered_data`) applies inclusive bounds before inserting gaps.
   A provider can fetch a wider window than the chart displays.
4. **Compute the chart.** Both `render/figure.py` and `browser/figure.py`
   call `prepare_chart` from `chart/preparation.py`. For indexed data,
   `prepare_series` in `chart/transforms.py` normalizes each series against
   its own first observation. Check `chart/modes/` for seasonal, rank, aligned
   and ridge behavior.
5. **Draw and deliver.** Matplotlib produces PNG bytes. Output dispatch in
   `render/output.py` handles files, stdout and inline graphics. This
   example writes a named file and skips terminal probes. For HTML, add
   `--backend plotly` and change the output suffix to `.html`. Plotly and
   the viewer assets are embedded for offline viewing.

## The MCP server

`termseries mcp` starts `mcp_server.py`, which only describes the tools. The
work happens in `service/`: `fetching.py` calls the same source functions as the
commands, `store.py` keeps the observations, and `plotting.py` and `comparing.py`
read them back. They reuse the command line's checks of ranges and mode options
and turn their errors into `ValueError`.

## What changes during interaction?

| Path | State and lifetime | First place to investigate |
| --- | --- | --- |
| Textual | The app owns current selections and refreshes. The launch settings describe the initial view. | `tui/` for user actions, `timeseries/cache.py` for observation reuse |
| Offline HTML with controls | The exporter prepares views from fetched observations. The page must work without a running Python process. | `browser/viewer.py` and `browser/assets/` |
| Live HTML with `--serve` | Browser requests can change the selection. Callbacks fetch data and prepare updated views. | `cli/live.py`, `browser/server.py` and `browser/snapshots.py` |

## Diagnose a mismatch

- **Both charts show the wrong numbers.** Check the raw observations,
  requested period, display bounds and shared transformation in that order.
  Compare against `tests/test_chart_contract.py`.
- **Only one backend differs.** Check its figure builder and drawing modules.
  Inspect labels, timezone and missing values before changing shared code.
- **The PNG looks right but the terminal saves a file.** Run
  `termseries info` in the affected terminal. Compare its TTY status,
  environment hints and probe results using the [output guide](output.md).
- **An offline page works but refresh fails.** Test the live callback and
  server separately from the browser controls. Verify that a failed fetch
  preserves the previous usable view.

See [Development](development.md) for change recipes and focused tests.
