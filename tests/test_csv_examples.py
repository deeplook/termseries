"""Run the actual offline commands printed in the CSV guide and README."""

import re
import shlex
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from termseries.cli import app

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("source", ["README.md", "docs/sources/csv.md"])
def test_csv_examples(
    source: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    fixture = ROOT / "docs/assets/sensors.csv"
    shutil.copy(fixture, tmp_path)
    text = (ROOT / source).read_text()
    if source.endswith("csv.md"):
        assert fixture.read_text() in text
    commands = re.findall(r"^termseries csv sensors\.csv.*$", text, re.MULTILINE)
    assert commands
    for i, command in enumerate(commands):
        output = Path(f"example-{i}.png")
        result = CliRunner().invoke(
            app, ["--output", str(output), *shlex.split(command)[1:]]
        )
        assert result.exit_code == 0, result.output
        assert output.read_bytes().startswith(b"\x89PNG")
