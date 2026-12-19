"""Public imports and command discovery after splitting the CLI package."""

import re

import pytest
from typer.testing import CliRunner

import termseries
from termseries import cli
from tests.cli.support import _plain


def test_public_command_imports() -> None:
    assert termseries.app is cli.app
    assert termseries.main is cli.main
    assert termseries.yahoo_cmd is cli.yahoo
    assert termseries.polymarket_cmd is cli.polymarket
    assert termseries.csv_cmd is cli.csv_cmd
    assert termseries.hass is cli.hass
    assert termseries.demo is cli.demo


@pytest.mark.parametrize(
    "command",
    [
        "yahoo",
        "polymarket",
        "csv",
        "hass",
        "obsidian",
        "info",
        "demo",
        "config",
        "capabilities",
        "show",
        "skills",
        "pane",
    ],
)
def test_command_help(command: str) -> None:
    result = CliRunner().invoke(cli.app, [command, "--help"], color=False)
    assert result.exit_code == 0, result.output
    assert command in result.output
    if command not in {
        "info",
        "demo",
        "config",
        "capabilities",
        "skills",
        "pane",
        "show",
    }:
        for option in ("--last", "--period", "--from", "--to", "--first"):
            assert option in result.output


@pytest.mark.parametrize(
    ("command", "count"),
    [
        ("", 7),
        ("yahoo", 8),
        ("polymarket", 3),
        ("csv", 6),
        ("hass", 5),
        ("obsidian", 3),
        ("info", 1),
        ("demo", 1),
        ("config", 2),
        ("capabilities", 1),
        ("skills", 2),
        ("pane", 1),
        ("show", 3),
    ],
)
def test_copyable_examples(command: str, count: int) -> None:
    args = [*command.split(), "-h"]
    outputs = []
    for color in (False, True):
        result = CliRunner().invoke(cli.app, args, color=color, env={"COLUMNS": "80"})
        assert result.exit_code == 0, result.output
        lines = [line.strip() for line in _plain(result.output).splitlines()]
        examples = lines[lines.index("Examples") + 1 :]
        headings = {
            "Yahoo Finance",
            "Other data sources",
            "All columns or selected columns",
        }
        commands = [line for line in examples if line and line not in headings]
        assert len(commands) == count
        for line in commands:
            assert re.fullmatch(
                r"termseries (?:--(?:mode|pane|legend-loc|right) [\w-]+ |--no-config )?"
                r"[a-z]+(?: [\w.,:/~°-]+)*",
                line,
            )
            if command:
                assert command in line.split()
        outputs.append(commands)
    assert outputs[0] == outputs[1]
