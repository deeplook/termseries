"""Run the actual offline commands printed in the CSV guide and README."""

import re
import shlex
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from termseries.cli import app

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "source", ["README.md", "docs/sources/csv.md", "docs/modes.md", "docs/examples.md"]
)
def test_csv_examples(
    source: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    fixture = ROOT / "docs/assets/sensors.csv"
    shutil.copy(fixture, tmp_path)
    text = (ROOT / source).read_text(encoding="utf-8")
    if source.endswith("csv.md"):
        assert fixture.read_text(encoding="utf-8") in text
    commands = re.findall(r"^termseries .*?csv sensors\.csv.*$", text, re.MULTILINE)
    assert commands
    for i, command in enumerate(commands):
        output = Path(f"example-{i}.png")
        result = CliRunner().invoke(
            app, ["--output", str(output), *shlex.split(command)[1:]]
        )
        assert result.exit_code == 0, result.output
        assert output.read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("kind", ["png", "html"])
def test_quick_start_offline(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if kind == "html":
        pytest.importorskip("plotly")
    monkeypatch.chdir(tmp_path)
    guide = (
        (ROOT / "docs/getting-started.md")
        .read_text(encoding="utf-8")
        .replace("\\\n", " ")
    )
    Path("temperature.csv").write_text(
        guide.split("```csv\n", 1)[1].split("```", 1)[0], encoding="utf-8"
    )
    output = Path(f"temperature.{kind}")
    command = next(
        line
        for line in guide.splitlines()
        if line.startswith("termseries ") and output.name in line
    )
    with patch("termseries.browser.webbrowser.open", return_value=True) as opened:
        result = CliRunner().invoke(app, shlex.split(command)[1:])
    assert result.exit_code == 0, result.output
    if kind == "png":
        assert output.read_bytes().startswith(b"\x89PNG")
        opened.assert_not_called()
    else:
        assert "Plotly.newPlot" in output.read_text(encoding="utf-8")
        opened.assert_called_once_with(output.resolve().as_uri())


def test_indexed_guide_commands(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copy(ROOT / "docs/assets/baselines.csv", tmp_path)
    guide = (ROOT / "docs/choosing-a-mode.md").read_text(encoding="utf-8")
    commands = re.findall(r"^termseries .*csv baselines\.csv.*$", guide, re.MULTILINE)
    assert len(commands) == 3
    for command in commands:
        result = CliRunner().invoke(app, shlex.split(command)[1:])
        assert result.exit_code == 0, result.output
    for name in ("start", "end", "tuesday"):
        assert Path(f"{name}.png").read_bytes().startswith(b"\x89PNG")
