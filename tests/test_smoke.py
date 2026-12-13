"""Exercise the installed module and both chart formats without a data service."""

import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

SENSORS = Path(__file__).resolve().parents[1] / "docs" / "assets" / "sensors.csv"


@pytest.mark.parametrize("kind", ["png", "html"])
def test_offline_chart(kind: str, tmp_path: Path) -> None:
    options = []
    if kind == "html":
        pytest.importorskip("plotly")
        options = ["--backend", "plotly"]
    else:
        options = ["--width", "800", "--height", "400"]

    # Ignore local preferences that would conflict with these backends.
    (tmp_path / ".termseries.env").write_text(
        "PROTOCOL=kitty\nRATIO=fill\n", encoding="utf-8"
    )
    output = tmp_path / f"indexed.{kind}"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "termseries",
            "--no-config",
            *options,
            "--mode",
            "indexed",
            "--output",
            output.name,
            "csv",
            str(SENSORS),
            "--last",
            "max",
        ],
        cwd=tmp_path,
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0, (result.stderr, result.stdout)
    if kind == "png":
        with Image.open(output) as image:
            assert image.format == "PNG"
            assert image.size == (800, 400)
            darkest, lightest = image.convert("L").getextrema()
            assert darkest < lightest
    else:
        html = output.read_text(encoding="utf-8")
        assert "Plotly.newPlot" in html
        assert "sensors.temp" in html and "sensors.humidity" in html
        assert '<script src="' not in html
