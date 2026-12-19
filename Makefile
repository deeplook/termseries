.PHONY: install lint format test coverage docs docs-build clean install-tool uninstall-tool docker-build docker-run docker-tui docker-test check-all

.PHONY: check test-fast test-full test-browser test-docker test-agents smoke verify

# Install once with make install. Checks use the locked environment offline.
RUN = uv run --locked --offline --all-extras
PYTEST = $(RUN) python -m pytest -q

# Allow: make docker-run yahoo TSLA AAPL
# Allow: make docker-tui yahoo TSLA AAPL
ifeq (docker-run,$(firstword $(MAKECMDGOALS)))
  ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
  $(eval $(ARGS):;@:)
else ifeq (docker-tui,$(firstword $(MAKECMDGOALS)))
  ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
  $(eval $(ARGS):;@:)
endif

# Install all dependencies including dev extras
install:
	uv sync --locked --all-extras

lint:
	uv run --extra dev ruff check src tests
	uv run --extra dev --extra browser --extra hass --extra mcp mypy src

format:
	uv run --extra dev ruff format src tests
	uv run --extra dev ruff check --fix src tests

test:
	uv run --extra dev pytest --cov=src --cov-report=term-missing

coverage:
	uv run --extra dev pytest --cov=src --cov-report=html --cov-report=term

docs:
	uv run --extra docs mkdocs serve

docs-build:
	uv run --extra docs mkdocs build --strict

clean:
	rm -rf dist build *.egg-info
	rm -rf .pytest_cache .mypy_cache .ruff_cache
	rm -rf htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +

install-tool:
	uv tool install --reinstall .

uninstall-tool:
	uv tool uninstall termseries

docker-build:
	docker compose build

docker-run:
	docker compose run --rm app $(ARGS)

docker-tui:
	docker compose run --rm app -i $(ARGS)

# Verify the Docker container runs correctly
docker-test:
	docker compose run --rm app --help

# These targets never format sources, install a global tool or run clean.
check:
	$(RUN) ruff check src tests
	$(RUN) ruff format --check src tests
	$(RUN) mypy src

test-fast:
	$(PYTEST) tests/cli tests/chart/test_transforms.py tests/timeseries/test_period.py \
		tests/timeseries/test_window.py tests/timeseries/test_gaps.py tests/sources/test_csv_source.py

# Keep the coverage threshold without replacing a developer's .coverage file.
test-full:
	@tmp=$$(mktemp -d) || exit 1; trap 'rm -rf "$$tmp"' EXIT; \
		COVERAGE_FILE="$$tmp/.coverage" $(PYTEST) --cov=src --cov-report=term tests

test-browser:
	$(PYTEST) -rs -m browser tests/browser/test_viewer_browser.py tests/integration/test_agent_examples.py

test-agents:
	$(PYTEST) -rs tests/integration/test_agent_examples.py tests/cli/test_reports.py tests/cli/test_automation.py tests/cli/test_skills.py tests/integration/test_skill_package.py

test-docker:
	$(PYTEST) -m docker tests/integration/test_docker.py

smoke:
	$(PYTEST) tests/test_smoke.py

# test-full includes smoke and available browser tests. Docker needs live Yahoo.
verify: check test-full
	@tmp=$$(mktemp -d) || exit 1; trap 'rm -rf "$$tmp"' EXIT; \
		$(RUN) mkdocs build --strict --site-dir "$$tmp/site"

check-all: verify
