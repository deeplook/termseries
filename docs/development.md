# Development and documentation

```sh
git clone https://github.com/deeplook/termseries.git
cd termseries
make install
uv run --no-sync pre-commit install
make check test-fast smoke
```

Ruff checks formatting and lint, mypy checks types, and pytest checks behavior.
See [Contributing](https://github.com/deeplook/termseries/blob/main/CONTRIBUTING.md)
for the pull-request workflow.

## Verification targets

Run `make install` once with network access and repeat after dependency changes.
It installs all extras from the lockfile. The targets below run uv offline.
Use GNU Make and a POSIX shell, or inspect the underlying commands with
`make -n TARGET` and run the Python tools directly.

| Target | What it checks |
| --- | --- |
| `make check` | Ruff lint, formatting in check mode and mypy. No source edits. |
| `make test-fast` | Offline CLI, CSV, period, window, gap and transformation tests. |
| `make smoke` | Launches the module in temporary directories, checks a nonblank 800 × 400 PNG and a standalone HTML chart with both sensor series. |
| `make test-full` | Regular pytest suite with a 90% combined statement and branch coverage threshold, including smoke and available browser tests. Docker is excluded. |
| `make test-agents` | Checks JSON reports, automation flags, skill resources and executable examples. |
| `make test-browser` | Chromium viewer interactions with local data. Check the skip summary if Chromium is unavailable. |
| `make test-docker` | Docker Compose build, help and a live Yahoo chart. Requires Docker and network access. |
| `make verify` | Runs `check`, `test-full` and the strict docs build. |

`make check-all` is an alias for `make verify`. Both keep existing coverage
reports and the local docs preview intact by using temporary directories.
Request `make format`, `make clean` and `make test-docker` separately when
needed. For persistent reports use `make coverage` or `make docs-build`.

To enable the Chromium checks after `make install`, run
`uv run --no-sync playwright install chromium --only-shell` with network access.
The smoke checks work without Chromium.

### Maintain the agent examples

The portable skill lives in `skills/termseries/`. Hatch copies it to
`termseries/_skill` in the wheel. Edit only the source directory.
Run `make install` before `make test-agents` to cache the build dependencies
for the offline packaging test. See [Skill installation](skills.md).
Keep its links relative
to that directory so the entire folder can be copied to another machine.
Run `make test-agents` after changing the skill, [Automation](automation.md)
or the [architecture walkthrough](architecture.md).

The tests run the `sh` examples in those documents through Typer in temporary
directories. Each command must occupy one line or use explicit shell line
continuations. Use the embedded CSV sample or the repository sensor fixture.
Use `--dry-run` for provider examples. The suite blocks provider requests and
external browser launches. When Chromium is installed it opens the exported
skill example offline, changes modes and checks the resulting values.
These tests also run under `make verify` and regular CI.

## Development recipes

Follow the [CSV walkthrough](architecture.md) to trace an entire request.
Run the examples below from the checkout root after `uv sync --locked --all-extras`.

### Change a flag or add a chart mode

1. Check both `uv run --no-sync termseries -h` and the relevant source help.
2. Add a regression test for the intended behavior. For flags, exercise
   invalid combinations as well as a successful invocation. For a numerical
   change, use a small fixture with known values and check both renderers.
3. Run the relevant tests and check copyable examples.

```sh
uv run --no-sync pytest tests/cli tests/integration/test_csv_examples.py
uv run --no-sync pytest tests/test_chart_contract.py tests/render tests/browser
```

### Check that the browser backend is optional

Use a separate environment so your main checkout retains all extras.
These commands use a POSIX shell. On Windows, set
`UV_PROJECT_ENVIRONMENT` to an unused temporary directory for the session.

```sh
(
  export UV_PROJECT_ENVIRONMENT="$(mktemp -d)/venv"
  uv sync --locked --extra dev &&
  uv run --no-sync pytest tests/cli tests/browser
)
```

Expect browser-only tests to skip. The core CLI must still start without Plotly.
For Windows portability, pass `encoding="utf-8"` when opening project text.
On Python 3.11 or newer you can check the example tests with
`uv run --no-sync python -X warn_default_encoding -m pytest tests/integration/test_csv_examples.py`.
Inspect the paths in warnings to distinguish project code from dependencies.

## Where to change the CLI

The console script and `python -m termseries` use the same Typer app. The
`termseries.cli` package keeps the original import paths available.

| Change | File under `src/termseries/cli/` |
| --- | --- |
| Register a command or edit its help examples | `app.py` |
| Declare a global flag or help panel | `options.py` |
| Resolve saved preferences and track their origins | `preferences.py`, `options.py` |
| Validate a flag or resolve a time range | `validation.py` |
| Resolve sizing, chart modes or output defaults | `config.py` |
| Change a source command or its shared time flags | `commands/<source>.py`, `commands/ranges.py` |
| Dispatch to the TUI or render a chart once | `pipeline.py` |
| Connect a source to live viewer callbacks | `live.py` |
| Change the config, info or demo commands | `commands/utility.py` |

The global callback in `options.py` validates flags and stores one frozen
`CliConfig` in the Typer context. Source commands read it with
`get_config(ctx)` from `termseries.cli.config`. For example, use
`get_config(ctx).tz` when resolving a time range. Add shared settings to
`CliConfig` or its sizing, chart or browser options. Keep live viewer
request data separate so a redraw cannot change the invocation defaults.

Use `_example` in `app.py` for each help example. Put global flags in
`options` and source arguments after the command. Keep prompts and
explanatory text off the command line so users can paste it directly.

For a new source, define its callback under `commands/`, register it in
`app.py`, and pass its fetch function to `_run_source` in `pipeline.py`.
Run `pytest tests/cli` to check option handling, imports and help output.

## Terminal and browser code

Start with the behavior you want to change. Numerical transformations belong
in `chart/` (`transforms.py` or a module under `chart/modes/`) so both backends
use the same values. Each renderer owns its drawing and layout.

| Area under `src/termseries/` | Responsibilities | Focused tests |
| --- | --- | --- |
| `sources/` | Where observations come from: CSV, Home Assistant, Obsidian, Polymarket and Yahoo, including each provider's interval choices | `pytest tests/sources tests/cli/test_sources.py` |
| `timeseries/` | Periods, windows, gaps, resampling, timestamps, trading-time clocks and the observation cache; independent of any renderer | `pytest tests/timeseries` |
| `chart/` | Transformations, mode choices, chart preparation, labels, legend placement and the aligned, rank, ridge and seasonal modes; independent of Matplotlib, Plotly and Textual | `pytest tests/chart tests/test_chart_contract.py` |
| `terminal/` | Protocol detection, inline image printing, environment checks, geometry, the clipboard, and `terminal/panes/` for Rex, HERDR and iTerm2 | `pytest tests/terminal` |
| `tui/` | `TuiConfig` holds launch settings. The app owns selections, timers and event handling. Dialogs, chart refresh and Ghostty graphics have separate modules. | `pytest tests/tui` |
| `render/` | Matplotlib figures, mode drawing, calendar axes, legends, PNG delivery and the themes in `render/styles/` | `pytest tests/render tests/test_chart_contract.py` |
| `browser/` | Plotly figures, mode drawing, HTML assembly and file output | `pytest tests/browser tests/test_chart_contract.py` |
| `browser/viewer.py`, `browser/server.py`, `browser/snapshots.py` | Offline view preparation, live selections, the local HTTP server and the data snapshots behind it | `pytest tests/browser` |

The template, styles, controls and time-axis script live in `browser/assets/`.
Edit those files directly. The exporter inlines them into a single document
without a frontend build step. Both standalone charts and controlled views use
`ticks.js`. Run `pytest tests/browser/test_viewer_browser.py` to exercise the exported
pages in Chromium, including a test with networking disabled.

## Preview the documentation

```sh
uv sync --extra docs
uv run --extra docs mkdocs serve
```

Open the local URL printed by MkDocs. Sources live in `docs/`, navigation and theme
in `mkdocs.yml`. The theme follows the same MkDocs Material setup as
[nfind](https://deeplook.github.io/nfind/).

## Build and check links

```sh
uv run --extra docs mkdocs build --strict
```

The build checks page links and anchors. `site/` is generated output and is ignored
by Git. A small hook in `tools/docs_hooks.py` includes the repository changelog,
license, screenshot, config template, validation report and offline gallery. The
gallery and validation source live in `docs/_source/`; local experiments in `work/`
are not required to build or publish the documentation.

Regenerate the gallery when its fixtures or rendering change:

```sh
uv run --extra browser python tools/browser_examples.py
```

## Regenerate the TUI image

The checked-in image uses the actual Textual controls and chart PNG, with
synthetic demo observations. Regenerate it from the repository root:

```sh
env -u NO_COLOR uv run python tools/capture_tui.py
cp work/tui-preview.png docs/assets/termseries-tui.png
```

The capture exports SVG and metadata under `work/`. PNG conversion uses
`rsvg-convert` from librsvg; CI publishes the checked-in PNG and does not need that
system tool. Intermediate preview files do not need to be committed.

## Publishing

The Pages workflow builds documentation on pull requests and publishes on pushes
to `main`, or a manual workflow run on `main`. Deployments use the `github-pages`
environment and GitHub's artifact-based Pages actions. Concurrent publishes are
serialized so an in-flight deployment is allowed to finish. No PyPI release or
version bump is needed for documentation-only changes.

## PyPI releases and provenance

The package version is defined only in `pyproject.toml`. Both
`termseries.__version__` and `termseries --version` read installed package
metadata generated from that value. After changing it, run `uv lock` and
`uv sync` to update the lockfile and editable installation.

The separate `Publish` workflow runs when a GitHub release is published. It builds
the wheel and source archive with `uv build`, then uses the pinned PyPA publishing
action with Trusted Publishing and signed PEP 740 attestations enabled. No package
is published just by pushing a branch or merging a pull request.

The PyPI project's Trusted Publisher must allow repository `deeplook/termseries`
and workflow `publish.yml`. The workflow currently has no GitHub environment, so
the publisher's optional environment field should be left unset. The repository
workflow grants `id-token: write`; it does not use a long-lived PyPI API token.

See [PyPI's attestation guide](https://docs.pypi.org/attestations/producing-attestations/)
for how attestations are created and [Trusted Publisher configuration](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
for the PyPI-side settings. Those settings are managed separately from this repo.

## Automated browser regressions

Install the optional browser test tools and Chromium:

```sh
uv sync --extra dev --extra browser --extra browser-test
uv run playwright install chromium --only-shell
uv run pytest tests/browser/test_viewer_browser.py
```

These headless tests use local fixture observations and no Yahoo traffic. They
cover palette/season colors, ticker changes with preserved controls, visibility,
rank/relative recalculation, atomic refresh, and failed-load recovery. They skip when Playwright or its Chromium binary
is unavailable; the `browser` marker allows selecting them separately.


## Floating Rex chart checks

Run the [floating chart example](output.md#floating-charts-in-rex) from a
checkout. To test the launcher in a disposable local Rex session, start
the server and run the following command on macOS or Linux.

```sh
TERMSERIES_TEST_REX=1 uv run --all-extras python -m pytest -q tests/terminal/panes/test_floating_panes.py
```

The live test checks tile geometry and focus, three toggle cycles with
the source file removed, replacement, resizing and concurrent requests
after manual closure. It opens three floating windows, including a saved PNG,
then checks that toggling and updating target the latest remaining chart.
It closes only the test session. The regular suite checks host selection and
rejects unsupported layouts without requiring a running terminal manager.

In an attached Rex client, confirm the first
frame is legible, Rex’s native ⌥⌘M hides and restores it without moving typing
focus, and resizing recomputes labels. Compare with a tiled split to decide
whether an overlay suits the available space.
