"""Run the agent-facing examples as CLI arguments, without a shell or providers."""

from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from PIL import Image

from termseries.cli import app
from termseries.terminal.panes import browser as browser_panes
from termseries.terminal.panes import session as panes
from tests.cli.support import runner

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/termseries"
EXAMPLES = SKILL / "references/examples.md"


def blocks(path: Path, language: str) -> list[str]:
    return re.findall(
        rf"^```{language}\n(.*?)^```$",
        path.read_text(encoding="utf-8"),
        flags=re.MULTILINE | re.DOTALL,
    )


def commands():
    for path in [
        ROOT / "docs/automation.md",
        ROOT / "docs/architecture.md",
        *sorted(SKILL.rglob("*.md")),
    ]:
        for block in blocks(path, "sh"):
            for line in block.replace("\\\n", " ").splitlines():
                args = shlex.split(line, comments=True)
                if not args:
                    continue
                if args[:3] == ["uv", "run", "--no-sync"]:
                    args = args[3:]
                assert args[0] == "termseries", (path, line)
                yield pytest.param(args[1:], id=f"{path.stem}-{line.split()[-1]}")


def test_agent_resources():
    entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = yaml.safe_load(entry.split("---", 2)[1])
    assert frontmatter["name"] == SKILL.name
    assert frontmatter["description"].strip()
    interface = yaml.safe_load(
        (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
    )
    assert "$" + SKILL.name in interface["interface"]["default_prompt"]
    for path in [ROOT / "AGENTS.md", *SKILL.rglob("*.md")]:
        for link in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
            if "://" not in link:
                target = (path.parent / link).resolve()
                assert target.is_relative_to(
                    SKILL if path.is_relative_to(SKILL) else ROOT
                )
                assert target.is_file(), (path, link)
    for reference in (SKILL / "references").glob("*.md"):
        assert reference.relative_to(SKILL).as_posix() in entry


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    fixture = Path("docs/assets/sensors.csv")
    fixture.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / fixture, fixture)
    (sample,) = blocks(EXAMPLES, "csv")
    Path("sensors.csv").write_text(sample, encoding="utf-8")
    return tmp_path


def run_example(args):
    with (
        patch(
            "requests.sessions.Session.request", side_effect=AssertionError("network")
        ),
        patch("webbrowser.open", side_effect=AssertionError("browser launch")),
    ):
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    return result


@pytest.mark.parametrize("args", commands())
def test_documented_command(workspace, args):
    if "plotly" in args:
        pytest.importorskip("plotly")
    if any(provider in args for provider in ("hass", "polymarket", "yahoo")):
        assert "--dry-run" in args
    if "--floating" in args:
        with (
            patch.object(panes, "_origin", return_value=("rex", "block:abcd")),
            patch.object(panes, "pane_size", return_value=(800, 480)),
            patch.object(panes, "display", return_value="rex") as display,
        ):
            run_example(args)
        display.assert_called_once()
        target = display.call_args.args[1]
        assert target.floating and target.new == ("indexed" in args)
        assert not list(workspace.glob("*.png"))
        return
    if "pane" in args:
        with (
            patch.object(browser_panes, "available", return_value=True),
            patch.object(browser_panes, "open_page") as shown,
        ):
            run_example(args)
        shown.assert_called_once()
        assert list((workspace / "home").rglob("*.html"))
        return
    result = run_example(args)
    if "--json" in args or "--dry-run" in args:
        payload = json.loads(result.stdout)
        assert payload["schema_version"] == 1
        if "--dry-run" in args:
            assert payload["status"] == "dry-run"
            assert payload["source"] in args
        elif "config" in args:
            assert payload["settings"]["BACKEND"]["value"] == "matplotlib"
        elif "info" in args:
            assert payload["inline_protocol"] is None
        else:
            assert "csv" in payload["sources"] and "indexed" in payload["modes"]
        return

    output = Path(args[args.index("--output") + 1])
    assert output.stat().st_size > 0
    if "--metadata" in args:
        assert not result.stdout
        path = Path(args[args.index("--metadata") + 1])
        report = json.loads(path.read_text(encoding="utf-8"))
        assert report["output"] == str(output)
        assert report["status"] == "success"
        assert len(report["series"]) == 2
    if output.suffix == ".png":
        with Image.open(output) as image:
            if "--metadata" in args:
                assert image.size == (report["width"], report["height"])
                assert report["mode"] == "indexed"
            image.verify()
        if output.name == "growth.png":
            # The traces should span the chart even years after the sample.
            with Image.open(output) as image:
                saturation = image.convert("HSV").getchannel("S")
                bounds = saturation.point(
                    lambda value: 255 if value > 100 else 0
                ).getbbox()
                assert bounds and bounds[2] - bounds[0] > image.width * 0.75
    else:
        html = output.read_text(encoding="utf-8")
        assert "Plotly.newPlot" in html
        assert all(label in html for label in report["series"])
        assert report["width"] is None and report["height"] is None


@pytest.fixture
def offline_page():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as api:
        try:
            browser = api.chromium.launch(headless=True)
        except playwright.Error as exc:
            if "Executable doesn" in str(exc):
                pytest.skip("Run playwright install chromium --only-shell")
            raise
        try:
            yield browser.new_page(offline=True)
        finally:
            browser.close()


def render_example(workspace, option):
    (command,) = [
        line
        for block in blocks(EXAMPLES, "sh")
        for line in block.splitlines()
        if option in line
    ]
    args = shlex.split(command)[1:]
    run_example(args)
    return workspace / args[args.index("--output") + 1]


@pytest.mark.browser
def test_skill_png_preview(workspace, offline_page):
    path = render_example(workspace, "--output growth.png")
    offline_page.goto(path.as_uri())
    image = offline_page.locator("img")
    assert image.is_visible()
    assert image.evaluate(
        "async i => { await i.decode(); return [i.naturalWidth, i.naturalHeight] }"
    ) == [1600, 900]


@pytest.mark.browser
def test_skill_chart_in_offline_browser(workspace, offline_page):
    pytest.importorskip("plotly")
    path = render_example(workspace, "--controls")
    page = offline_page
    page.goto(path.as_uri())
    page.wait_for_function("document.getElementById('chart')?.data?.length === 2")
    page.select_option("#mode", "indexed")
    page.wait_for_function("document.getElementById('chart').data[0].y[0] === 100")
    values = page.evaluate("document.getElementById('chart').data.map(t => t.y.at(-1))")
    assert values == pytest.approx([95, 140])
