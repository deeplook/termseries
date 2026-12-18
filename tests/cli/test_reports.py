"""Public discovery reports remain parseable with and without browser extras."""

import json
from unittest.mock import patch

from termseries.cli import app
from termseries.types import Mode
from tests.cli.support import runner


def report(*args):
    result = runner.invoke(app, [*args, "--json"], color=True)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == 1
    return payload


def test_config_json(tmp_path):
    path = tmp_path / "theme.env"
    path.write_text("LEGEND=false\nTHEME=dark\nHASS_TOKEN=secret\n", encoding="utf-8")
    payload = report("--config", str(path), "--theme", "auto", "config")
    assert payload["source"] == str(path)
    assert payload["settings"]["LEGEND"] == {"value": False, "origin": "file"}
    assert payload["settings"]["THEME"] == {"value": "auto", "origin": "CLI"}
    assert "secret" not in str(payload)


def test_info_json_avoids_probes_and_private_environment(monkeypatch):
    monkeypatch.setenv("SSH_CONNECTION", "private-address")
    with patch(
        "termseries.terminal.detect.detect_supported_image_protocols",
        side_effect=AssertionError,
    ):
        payload = report("--no-config", "info")
    assert payload["stdout_is_tty"] is False
    assert payload["inline_protocol"] is None
    assert "private-address" not in str(payload)


def test_capabilities_without_plotly():
    with patch("termseries.cli.reports.find_spec", return_value=None):
        payload = report("--no-config", "capabilities")
    assert payload["backends"]["plotly"] == {"available": False, "format": "html"}
    assert payload["backends"]["matplotlib"]["available"]
    assert set(payload["modes"]) == {m.value for m in Mode}
    assert set(payload["sources"]) == {"csv", "hass", "obsidian", "polymarket", "yahoo"}


def test_capabilities_distinguish_splits_and_floating_windows():
    payload = report("--no-config", "capabilities")
    assert set(payload["panes"]) == {"rex", "herdr", "iterm2"}
    assert payload["floating_panes"] == ["rex"]


def test_human_capabilities_without_plotly():
    with patch("termseries.cli.reports.find_spec", return_value=None):
        result = runner.invoke(app, ["--no-config", "capabilities"])
    assert result.exit_code == 0, result.output
    assert "Sources: yahoo" in result.stdout
    assert "Modes: absolute, indexed" in result.stdout
    assert "matplotlib (png): available" in result.stdout
    assert "plotly (html): not installed" in result.stdout
