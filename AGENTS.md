# Working on termseries

Termseries plots time series as PNG charts, a Textual TUI and Plotly HTML.
Use Python 3.10-compatible syntax. CI covers Python 3.10 through 3.15 and
has a separate Windows job.

## Start here

Run from the checkout root. Check for existing edits before changing files.

```sh
git status --short --branch
uv sync --locked --all-extras
uv run --no-sync python -c "import termseries; print(termseries.__file__)"
uv run --no-sync termseries -h
```

The import should point into this checkout's `src/termseries/`. A globally
installed `termseries` can be a different version. From another directory use
`uv run --project /path/to/termseries termseries -h`.

Read [Architecture](docs/architecture.md) for the execution path and
[Development](docs/development.md) for the file map and task recipes.
[CONTRIBUTING.md](CONTRIBUTING.md) covers the pull request workflow.

## Reproduce a problem

- Prefer `docs/assets/sensors.csv` for offline work. Use `--last max` for
  historical fixtures. Place global flags before the command and source flags
  after it.
- Pass `--no-config` for deterministic output. To investigate saved settings,
  run `termseries config`. The first file found wins. Check
  [Configuration](docs/configuration.md) before changing precedence.
- Use explicit filenames in a temporary directory. Automatic output may write
  PNGs into the working directory. Terminal probes depend on real TTYs.
- Keep provider calls mocked in unit tests. Use live data only when relevant
  and report which behavior depended on the network.
- Keep local dotenv files and Home Assistant credentials out of commits,
  fixtures, screenshots and logs.

## Verification shortcuts

With GNU Make and a POSIX shell, use `make check` for static checks,
`make test-fast` for the offline subset and `make smoke` for real CLI
exports. Use `make verify` for the regular suite and strict docs build.
`make test-browser` isolates Chromium interactions. `make test-docker`
is separate because it builds an image and fetches live data.

## Choose a test path

After syncing, prefix pytest paths below with `uv run --no-sync pytest`.
Start with the smallest relevant selection, then cover affected callers.

| Change | Test selection |
| --- | --- |
| Flags, configuration, commands | `tests/cli` |
| Provider | Matching file such as `tests/test_polymarket.py` and `tests/cli/test_sources.py` |
| Time ranges and gaps | `tests/test_period.py tests/test_window.py tests/test_gaps.py` |
| Numerical changes | `tests/test_chart_contract.py tests/render/test_transforms.py` plus the mode's tests |
| PNG and terminal output | `tests/render tests/test_terminal.py tests/test_detect.py` |
| Textual interaction | `tests/tui` |
| HTML and live viewer | `tests/browser tests/test_viewer.py tests/test_viewer_server.py` |
| Browser interaction | `tests/test_viewer_browser.py` with Chromium installed |
| Automation and portable skill | `make test-agents` (includes skill installation, packaging and executable examples) |
| Guide commands | `tests/test_csv_examples.py` |

## Keep changes consistent

- Preserve public imports from `termseries` and `termseries.cli`. Check
  `tests/cli/test_registration.py` before moving a command.
- Resolve preferences once in the global callback. Read typed settings with
  `get_config(ctx)`. Keep mutable viewer requests separate.
- Keep numerical transformations shared across renderers. Test values and
  labels before investigating backend-specific styling.
- Keep Plotly optional. When changing imports, check the installation without
  browser extras using the recipe in the development guide.
- Read and write project text fixtures, Markdown and generated HTML with
  explicit UTF-8. Use bytes for PNGs. Use temporary paths for generated files.
- Keep help examples directly copyable. Update the relevant guide and
  Unreleased changelog for user-facing behavior. Edit source pages, then
  check the strict docs build. Generated `site/` is disposable.

## Before handing off

- Review `git diff`, `git diff --cached` and `git status --short`. Preserve
  unrelated edits and untracked files. Stage only intended paths.
- Report checks run, skips and any unverified platform or terminal behavior.
  A simulated terminal reply verifies protocol dispatch only.
- Keep commits local unless the user asks to push. A push to `main` triggers
  CI and publishes GitHub Pages.
- Never release without explicit user consent. Push approval does not grant
  approval to tag, publish a GitHub release or upload packages. Publishing
  a GitHub release triggers PyPI publication.
