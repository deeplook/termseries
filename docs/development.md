# Development and documentation

```sh
git clone https://github.com/deeplook/termseries.git
cd termseries
uv sync --all-extras
uv run pre-commit install
make test
```

Ruff checks formatting and lint, mypy checks types, and pytest checks behavior.
See [Contributing](https://github.com/deeplook/termseries/blob/main/CONTRIBUTING.md)
for the pull-request workflow.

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
in `chart.py` or the appropriate mode module so both backends use the same
values. Each renderer owns its drawing and layout.

| Area under `src/termseries/` | Responsibilities | Focused tests |
| --- | --- | --- |
| `tui/` | `TuiConfig` holds launch settings. The app owns selections, timers and event handling. Dialogs, chart refresh and Ghostty graphics have separate modules. | `pytest tests/tui` |
| `render/` | Matplotlib figures, mode drawing, calendar axes, legends and terminal output | `pytest tests/render tests/test_chart_contract.py` |
| `browser/` | Plotly figures, mode drawing, HTML assembly and file output | `pytest tests/browser tests/test_chart_contract.py` |
| `viewer.py`, `viewer_server.py` | Offline view preparation, live selections and the local HTTP server | `pytest tests/test_viewer.py tests/test_viewer_server.py` |

The template, styles, controls and time-axis script live in `browser/assets/`.
Edit those files directly. The exporter inlines them into a single document
without a frontend build step. Both standalone charts and controlled views use
`ticks.js`. Run `pytest tests/test_viewer_browser.py` to exercise the exported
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
uv run pytest tests/test_viewer_browser.py
```

These headless tests use local fixture observations and no Yahoo traffic. They
cover palette/season colors, ticker changes with preserved controls, visibility,
rank/relative recalculation, atomic refresh, and failed-load recovery. They skip when Playwright or its Chromium binary
is unavailable; the `browser` marker allows selecting them separately.
