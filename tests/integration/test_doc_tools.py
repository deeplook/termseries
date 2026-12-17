"""Run the offline documentation generators outside the checkout."""

import runpy
import shutil
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.mark.parametrize(
    ("script", "artifact", "marker"),
    [
        ("browser_examples.py", "docs/_source/browser-examples.html", "Plotly.newPlot"),
        ("capture_tui.py", "work/tui-preview.svg", "data:image/png;base64,"),
    ],
)
def test_documentation_generator(tmp_path, monkeypatch, script, artifact, marker):
    if script == "browser_examples.py":
        pytest.importorskip("plotly")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.chdir(tmp_path)
    # The gallery locates docs relative to __file__, the TUI uses the cwd.
    tools = tmp_path / "tools"
    tools.mkdir()
    path = shutil.copy(TOOLS / script, tools)
    runpy.run_path(str(path), run_name="__main__")
    assert marker in (tmp_path / artifact).read_text(encoding="utf-8")
