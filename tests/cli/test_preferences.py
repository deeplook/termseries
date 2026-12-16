"""Saved chart preferences and their CLI overrides."""

from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.cli import app
from termseries.cli.config import get_config
from termseries.types import ColorCycle, LineStyle
from tests.cli.support import _plain, runner


@pytest.fixture
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    return tmp_path / ".termseries.env"


def report(*flags: str) -> str:
    result = runner.invoke(app, [*flags, "config"])
    assert result.exit_code == 0, result.output
    return " ".join(_plain(result.output).split())


def test_typed_settings_reach_source(local: Path) -> None:
    local.write_text(
        "RATIO=3:2\nCOLORS=Set2\nLINE_STYLE=step-post\nLEGEND=off\nTZ=Europe/Berlin\n"
    )
    with patch("termseries.cli.commands.yahoo._run_source") as run:
        result = runner.invoke(app, ["yahoo", "FAKE"])
    assert result.exit_code == 0, result.output
    config = get_config(run.call_args.args[0])
    assert config.size.ratio == (3, 2)
    assert config.colors is ColorCycle.Set2
    assert config.line_style is LineStyle.step_post
    assert config.legend is False
    assert config.tz == "Europe/Berlin"


def test_file_selection_and_origins(local: Path) -> None:
    home = Path.home() / ".config/termseries/termseries.env"
    home.parent.mkdir(parents=True)
    home.write_text("THEME=dark\n")
    assert "THEME dark file" in report()
    local.write_text("LEGEND=false\nHASS_TOKEN=secret\n")
    text = report()
    assert str(local) in text and "secret" not in text and "HASS_TOKEN" not in text
    assert "THEME auto default" in text
    assert "LEGEND false file" in text
    other = local.with_name("custom.env")
    other.write_text("backend=plotly\n")
    with patch("termseries.browser.require_plotly", side_effect=AssertionError):
        text = report("--config", str(other))
    assert str(other) in text and "BACKEND plotly file" in text
    assert "LEGEND true default" in text
    assert "THEME auto default" in text
    assert "disabled" in report("--no-config")
    assert "LEGEND true default" in report("--no-config")


def test_flags_override_saved_values_even_when_equal_to_defaults(local: Path) -> None:
    local.write_text(
        "BACKEND=plotly\nLEGEND=false\nTZ=bad/zone\nTHEME=dark\nRATIO=2:1\n"
    )
    text = report(
        "--backend",
        "matplotlib",
        "--legend",
        "--tz",
        "UTC",
        "--theme",
        "auto",
        "--ratio",
        "4:1",
    )
    assert "Warning" not in text
    for setting in (
        "BACKEND matplotlib",
        "LEGEND true",
        "TZ UTC",
        "THEME auto",
        "RATIO 4:1",
    ):
        assert f"{setting} CLI" in text


def test_invalid_preferences_fall_back_individually(local: Path) -> None:
    local.write_text(
        "RATIO=0:1\nCOLORS=bad\nTZ=bad/zone\nLEGEND=maybe\nLINE_STYLE=bad\nBACKEND=bad\nPROTOCOL=kitty\n"
    )
    text = report()
    assert text.count("Warning") == 6
    for setting in (
        "RATIO 4:1",
        "COLORS tab10",
        "TZ UTC",
        "LEGEND true",
        "LINE_STYLE linear",
        "BACKEND matplotlib",
    ):
        assert f"{setting} default" in text
    assert "PROTOCOL kitty file" in text


def test_config_errors(local: Path) -> None:
    for flags in (
        ["--config", "missing.env"],
        ["--config", "."],
        ["--config", "a", "--no-config"],
    ):
        result = runner.invoke(app, [*flags, "config"])
        assert result.exit_code == 2
        assert "--config" in _plain(result.output)


def test_ratio_defaults(local: Path) -> None:
    assert "RATIO fit default" in report("-i")
    assert "RATIO 4:1 default" in report()


def test_help_groups() -> None:
    result = runner.invoke(app, ["-h"])
    assert result.exit_code == 0
    text = _plain(result.output)
    assert ".termseries.env" in text
    for group, flag in [
        ("Browser", "--serve"),
        ("Chart size", "--width"),
        ("Chart mode", "--mode"),
        ("Appearance", "--legend"),
        ("Mode-specific options", "--rank-one"),
    ]:
        assert flag in text.split(group, 1)[1].split("╰", 1)[0]


def test_demo_propagates_config_selection_and_overrides(local: Path) -> None:
    local.write_text("LEGEND=true\n")
    for flags in (
        ["--no-config"],
        ["--config", str(local), "--line-style", "step-mid", "--no-legend"],
    ):
        with patch("termseries.cli.commands.utility.subprocess.run") as run:
            result = runner.invoke(app, [*flags, "demo"])
        assert result.exit_code == 0, result.output
        assert run.call_count == 4
        for call in run.call_args_list:
            child = call.args[0][3:]
            assert child[: len(flags)] == flags
