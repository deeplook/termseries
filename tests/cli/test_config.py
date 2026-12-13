"""Configuration passed from the global callback to source commands."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest

from termseries.cli import app
from termseries.cli.config import CliConfig, get_config
from termseries.types import Mode
from tests.cli.support import runner


def _invoke(*options: str) -> CliConfig:
    with patch("termseries.cli.commands.yahoo._run_source") as run:
        result = runner.invoke(app, [*options, "yahoo", "FAKE"])
    assert result.exit_code == 0, result.output
    return get_config(run.call_args.args[0])


def test_alignment_is_read_only_and_scoped_to_one_invocation():
    config = _invoke("--mode", "aligned", "--align", "FAKE=2026-01-01T00:00:00Z")
    assert config.chart.mode is Mode.aligned
    event = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert config.chart.align == {"FAKE": event}
    with pytest.raises(TypeError):
        config.chart.align["OTHER"] = event
    with pytest.raises(FrozenInstanceError):
        config.chart.mode = Mode.rank
    assert not _invoke().chart.align


def test_sizing_defaults_depend_on_interactivity():
    assert _invoke("--interactive").size.ratio is None
    assert _invoke().size.ratio == (4, 1)


def test_missing_configuration_fails_at_context_boundary():
    with pytest.raises(RuntimeError, match="not initialized"):
        get_config(Mock(obj={}))
