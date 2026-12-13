"""Browser backend option combinations and optional dependency handling."""

from __future__ import annotations

import builtins
from unittest.mock import patch

import pytest
from click.testing import Result
from typer.testing import CliRunner

from termseries.browser import require_plotly
from termseries.cli import app
from tests.browser.support import DATA


def test_missing_extra() -> None:
    original = builtins.__import__

    def without_plotly(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("plotly"):
            raise ImportError("not installed")
        return original(name, *args, **kwargs)  # type: ignore[arg-type]

    with patch("builtins.__import__", side_effect=without_plotly):
        with pytest.raises(RuntimeError, match=r"termseries\[browser\]"):
            require_plotly()
        result = CliRunner().invoke(app, ["--backend", "plotly", "yahoo", "FAKE"])
        assert result.exit_code != 0
        assert "browser" in result.output


@pytest.mark.parametrize(
    "options",
    [
        ["--interactive"],
        ["--copy"],
        ["--output", "bad.png"],
        ["--output", "-", "--open"],
        ["--protocol", "kitty"],
    ],
)
def test_incompatible_options(options: list[str]) -> None:
    result = CliRunner().invoke(app, ["--backend", "plotly", *options, "yahoo", "FAKE"])
    assert result.exit_code != 0


def test_cli_html_stdout() -> None:
    pytest.importorskip("plotly")
    with patch("termseries.cli.fetch_yahoo_series", return_value=DATA):
        result = CliRunner().invoke(
            app,
            [
                "--backend",
                "plotly",
                "--width",
                "1920",
                "--height",
                "1080",
                "--output",
                "-",
                "yahoo",
                "FAKE",
            ],
        )
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("<html>")
    assert "Fetching" not in result.stdout
    assert "width:1920px" in result.stdout
    assert "height:1080px" in result.stdout


def test_cli_fragment_stdout() -> None:
    pytest.importorskip("plotly")
    with patch("termseries.cli.fetch_yahoo_series", return_value=DATA):
        result = CliRunner().invoke(
            app,
            [
                "--backend",
                "plotly",
                "--html-fragment",
                "--output",
                "-",
                "yahoo",
                "FAKE",
            ],
        )
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith('<div style="container-type:inline-size')
    assert "Fetching" not in result.stdout


def test_fragment_requires_browser_backend() -> None:
    result = CliRunner().invoke(app, ["--html-fragment", "yahoo", "FAKE"])
    assert result.exit_code != 0
    assert "requires" in result.output and "plotly" in result.output


def _invoke_fill(*args: str) -> Result:
    with patch("termseries.cli.fetch_yahoo_series", return_value=DATA):
        return CliRunner().invoke(app, [*args, "yahoo", "FAKE"])


def test_cli_ratio_fill_document_and_fragment() -> None:
    pytest.importorskip("plotly")
    doc = _invoke_fill(
        "--backend", "plotly", "--ratio", "fill", "--theme", "dark", "--output", "-"
    )
    assert doc.exit_code == 0, doc.output
    assert "background:#111}" in doc.stdout
    assert "height:100vh; width:100%;" in doc.stdout
    frag = _invoke_fill(
        "--backend", "plotly", "--ratio", "fill", "--html-fragment", "--output", "-"
    )
    assert frag.exit_code == 0, frag.output
    assert frag.stdout.startswith('<div style="width:100%;height:100%')


@pytest.mark.parametrize(
    "args,message",
    [
        (["--ratio", "fill"], "requires --backend plotly"),
        (["--ratio", "fill", "--interactive"], "requires --backend plotly"),
        (["--backend", "plotly", "--ratio", "fill", "--controls"], "--controls"),
        (["--backend", "plotly", "--ratio", "fill", "--serve"], "--serve"),
        (["--backend", "plotly", "--ratio", "fill", "--width", "800"], "--width"),
    ],
)
def test_cli_ratio_fill_invalid_combinations(args: list[str], message: str) -> None:
    result = _invoke_fill(*args)
    assert result.exit_code != 0
    assert message in " ".join(result.output.split())


def test_help_mentions_fill() -> None:
    for flag in ("--help", "-h"):
        result = CliRunner().invoke(app, [flag], terminal_width=200)
        assert result.exit_code == 0
        assert "fill" in result.output
