"""Public imports and command discovery after splitting the CLI package."""

import pytest
from typer.testing import CliRunner

import termseries
from termseries import cli


def test_public_command_imports() -> None:
    assert termseries.app is cli.app
    assert termseries.main is cli.main
    assert termseries.yahoo_cmd is cli.yahoo
    assert termseries.polymarket_cmd is cli.polymarket
    assert termseries.csv_cmd is cli.csv_cmd
    assert termseries.hass is cli.hass
    assert termseries.demo is cli.demo


@pytest.mark.parametrize(
    "command", ["yahoo", "polymarket", "csv", "hass", "obsidian", "info", "demo"]
)
def test_command_help(command: str) -> None:
    result = CliRunner().invoke(cli.app, [command, "--help"], color=False)
    assert result.exit_code == 0, result.output
    assert command in result.output
    if command not in {"info", "demo"}:
        for option in ("--last", "--period", "--from", "--to", "--first"):
            assert option in result.output
