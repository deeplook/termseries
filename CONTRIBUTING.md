# Contributing

See the [architecture walkthrough](docs/architecture.md) and [repository guide for coding agents](AGENTS.md) for entry points and focused tests.

## Development Setup

1. Clone the repository
2. Install dependencies: `uv sync --all-extras`
3. Install pre-commit hooks: `uv run pre-commit install`

## Code Style

This project uses:
- `ruff` for linting and formatting
- `mypy` for type checking

Run `make lint` to check, `make format` to auto-fix.

## Testing

Start with `make check`, `make test-fast` and `make smoke`. Run `make verify`
for the full regular suite with coverage and a strict documentation build.
See [verification targets](docs/development.md#verification-targets) for
Chromium, Docker and offline setup.

## Pull Requests

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run `make verify`
5. Submit a pull request

## Documentation

Edit the guides in `docs/` and navigation in `mkdocs.yml`. Preview with
`uv run --extra docs mkdocs serve`; validate with
`uv run --extra docs mkdocs build --strict`. See
[the documentation development guide](docs/development.md) for publication details.
