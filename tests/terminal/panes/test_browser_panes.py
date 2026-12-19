"""HTML charts in terminal-browser splits, with a fake executable."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest

from termseries.cli import app
from termseries.terminal.panes import browser, rex
from termseries.terminal.panes import session as panes
from termseries.terminal.panes.session import PaneOptions
from tests.browser.support import needs_plotly
from tests.cli.support import runner

pytestmark = pytest.mark.skipif(os.name != "posix", reason="needs a POSIX terminal")

_FAKE = """#!{python}
import json, os, pathlib, sys
home = pathlib.Path({home!r})
args = sys.argv[1:]
with open(home / "calls", "a") as log:
    log.write(json.dumps(args) + "\\n")
if (home / "fail").exists():
    sys.exit((home / "fail").read_text())
state = home / "browsers"
browsers = json.loads(state.read_text()) if state.exists() else []
if args[0] == "open":
    key = f"9-{{len(browsers) + 1}}"
    browsers.append({{"key": key, "inCurrentTab": True,
                     "tabs": [{{"id": 1, "url": args[1]}}]}})
    print(f"opened {{key}} (terminal-browser ls for details)")
elif args[0] == "ls":
    print(json.dumps({{"browsers": browsers}}))
elif "eval" in args:
    target = next(b for b in browsers if b["key"] == args[2])
    target["tabs"][0]["url"] = json.loads(args[-1].partition(" = ")[2])
state.write_text(json.dumps(browsers))
"""


class FakeBrowser:
    def __init__(self, home: Path) -> None:
        self.home = home

    @property
    def calls(self) -> list[list[str]]:
        log = self.home / "calls"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def count(self, command: str) -> int:
        return sum(call[0] == command for call in self.calls)

    def urls(self) -> list[str]:
        records = json.loads((self.home / "browsers").read_text())
        return [item["tabs"][0]["url"] for item in records]

    def navigate(self, index: int, url: str) -> None:
        state = self.home / "browsers"
        records = json.loads(state.read_text())
        records[index]["tabs"][0]["url"] = url
        state.write_text(json.dumps(records))

    def fail(self, message: str) -> None:
        (self.home / "fail").write_text(message)


@pytest.fixture()
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeBrowser:
    home = tmp_path / "fake"
    home.mkdir()
    script = home / browser.COMMAND
    script.write_text(_FAKE.format(python=sys.executable, home=str(home)))
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(home), prepend=os.pathsep)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    for name in (
        "REX_BLOCK",
        "HERDR_PANE_ID",
        "ITERM_SESSION_ID",
        "SSH_CONNECTION",
        "SSH_CLIENT",
        "SSH_TTY",
    ):
        monkeypatch.delenv(name, raising=False)
    return FakeBrowser(home)


@pytest.fixture()
def sample(tmp_path: Path) -> str:
    path = tmp_path / "sample.csv"
    path.write_text("2024-01-01,1\n2024-01-02,2\n", encoding="utf-8")
    return str(path)


@pytest.mark.parametrize(
    ("split", "percent", "expected"),
    [
        ("below", 50, ["down", "0.5"]),
        ("above", 40, ["up", "0.4"]),
        ("left", 1, ["left", "0.2"]),
        ("right", 99, ["right", "0.95"]),
    ],
)
def test_placement(
    fake: FakeBrowser, split: str, percent: int, expected: list[str]
) -> None:
    browser.open_page("file:///a.html", PaneOptions(split=split, percent=percent))
    direction, size = expected
    assert fake.calls[-1] == [
        "open",
        "file:///a.html",
        "--split",
        direction,
        "--size",
        size,
    ]


def test_second_chart_reuses_the_pane(fake: FakeBrowser) -> None:
    for name in ("a", "b", 'c"d'):
        browser.open_page(f"file:///{name}.html", PaneOptions())
    assert fake.count("open") == 1
    assert fake.urls() == ['file:///c"d.html']
    assert fake.calls[-1] == ["action", "--browser", "9-1", "done"]


def test_viewer_state_in_the_url_does_not_prevent_reuse(fake: FakeBrowser) -> None:
    browser.open_page("http://127.0.0.1:1/chart", PaneOptions())
    fake.navigate(0, "http://127.0.0.1:1/chart?items=1#x")
    browser.open_page("file:///b.html", PaneOptions())
    assert fake.count("open") == 1


def test_page_the_user_navigated_away_from_is_kept(fake: FakeBrowser) -> None:
    browser.open_page("file:///a.html", PaneOptions())
    fake.navigate(0, "https://example.org/")
    browser.open_page("file:///b.html", PaneOptions())
    assert fake.urls() == ["https://example.org/", "file:///b.html"]


def test_new_pane_leaves_the_reusable_one(fake: FakeBrowser) -> None:
    browser.open_page("file:///a.html", PaneOptions())
    browser.open_page("file:///b.html", PaneOptions(new=True))
    browser.open_page("file:///c.html", PaneOptions())
    assert fake.urls() == ["file:///c.html", "file:///b.html"]


def test_unreadable_state_opens_a_new_pane(fake: FakeBrowser) -> None:
    browser.open_page("file:///a.html", PaneOptions())
    (state,) = browser._cache().glob("*.json")
    state.write_text("[]", encoding="utf-8")
    browser.open_page("file:///b.html", PaneOptions())
    assert fake.count("open") == 2


def test_stale_block_opens_nothing(
    fake: FakeBrowser, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("REX_BLOCK", "block:1")
    with (
        patch.object(panes, "lineage", return_value=[10]),
        patch.object(rex, "processes", return_value={99}),
    ):
        assert not browser.present("file:///a.html", PaneOptions(), quiet=False)
    assert "Cannot verify" in capsys.readouterr().err
    assert fake.calls == []


def test_remote_session_is_refused(
    fake: FakeBrowser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_CONNECTION", "1 2 3 4")
    with pytest.raises(RuntimeError, match="local terminal"):
        browser.open_page("file:///a.html", PaneOptions())
    assert fake.calls == []


@pytest.mark.parametrize("moved", [True, False])
def test_rex_focus_is_given_back(fake: FakeBrowser, moved: bool) -> None:
    seen = Mock(side_effect=["block:mine", "block:new" if moved else "block:mine"])
    with (
        patch.object(panes, "_origin", return_value=("rex", "block:mine")),
        patch.object(rex, "focused", seen),
        patch.object(rex, "focus") as focus,
    ):
        browser.open_page("file:///a.html", PaneOptions("rex"))
    if moved:
        focus.assert_called_once_with("block:mine", "block:mine")
    else:
        focus.assert_not_called()


def test_rex_reports_the_focus_of_the_callers_window() -> None:
    def window(*blocks: str) -> dict[str, Any]:
        return {
            "focused_block_id": blocks[-1],
            "layers": [{"blocks": [{"block_id": name} for name in blocks]}],
        }

    view = {"windows": [window("x", "y"), window("mine", "other")]}
    with patch.object(rex, "query", return_value=view):
        assert rex.focused("mine") == "other"
        assert rex.focused("gone") is None


def test_pages_are_private_and_limited(fake: FakeBrowser) -> None:
    with patch.object(browser, "_KEPT_PAGES", 3):
        paths = [browser.save_page("<p>ä</p>", "chart.html") for _ in range(5)]
    kept = list(browser._cache().glob("*.html"))
    assert len(kept) == 3
    assert paths[-1] in kept
    assert paths[-1].read_text(encoding="utf-8") == "<p>ä</p>"
    assert stat.S_IMODE(paths[-1].stat().st_mode) == 0o600
    assert stat.S_IMODE(paths[-1].parent.stat().st_mode) == 0o700


def test_timeout_is_reported(fake: FakeBrowser) -> None:
    import subprocess

    expired = subprocess.TimeoutExpired("x", 1)
    with (
        patch.object(browser.subprocess, "run", side_effect=expired),
        pytest.raises(RuntimeError, match="Timed out"),
    ):
        browser.open_page("file:///a.html", PaneOptions(new=True))


# --- Command line ---------------------------------------------------------


_PLOTLY = ["--no-config", "--backend", "plotly"]


@needs_plotly
def test_chart_in_a_pane(fake: FakeBrowser, sample: str, tmp_path: Path) -> None:
    report = tmp_path / "chart.json"
    args = [*_PLOTLY, "--output", "pane", "--metadata", str(report), "csv", sample]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["output"] == "pane"
    page = Path(payload["html"])
    assert fake.urls() == [page.as_uri()]
    # Without a size the chart fills the pane.
    assert "100vh" in page.read_text(encoding="utf-8")


@needs_plotly
def test_failure_keeps_the_page(fake: FakeBrowser, sample: str, tmp_path: Path) -> None:
    fake.fail("no pane for you")
    report = tmp_path / "chart.json"
    args = [*_PLOTLY, "--output", "pane", "--metadata", str(report), "csv", sample]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "no pane for you" in result.output
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["output"] == payload["html"]
    assert Path(payload["output"]).is_file()


@needs_plotly
def test_missing_tool_is_reported_before_fetching(
    fake: FakeBrowser, sample: str
) -> None:
    with (
        patch.object(browser.shutil, "which", return_value=None),
        patch("termseries.cli.fetch_csv_series") as fetch,
    ):
        result = runner.invoke(app, [*_PLOTLY, "--output", "pane", "csv", sample])
    assert result.exit_code == 2
    assert "terminal-browser" in result.output
    fetch.assert_not_called()


@needs_plotly
@pytest.mark.parametrize("flag", ["--floating", "--html-fragment", "--open"])
def test_unsupported_flags(fake: FakeBrowser, sample: str, flag: str) -> None:
    result = runner.invoke(app, [*_PLOTLY, "--output", "pane", flag, "csv", sample])
    assert result.exit_code == 2
    assert fake.calls == []


@needs_plotly
def test_live_viewer_opens_the_chart_page(fake: FakeBrowser, sample: str) -> None:
    with patch("termseries.browser.server.serve_viewer") as serve:
        args = [*_PLOTLY, "--serve", "--output", "pane", "csv", sample]
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    serve.call_args.kwargs["opener"]("http://127.0.0.1:81/")
    assert fake.urls() == ["http://127.0.0.1:81/chart"]


def test_opener_runs_beside_the_server() -> None:
    from threading import Event

    from termseries.browser import server

    called = Event()
    listener = Mock(server_port=81)
    listener.serve_forever.side_effect = lambda: called.wait(5)
    listener.__enter__ = Mock(return_value=listener)
    listener.__exit__ = Mock(return_value=False)
    with (
        patch.object(server, "make_server", return_value=listener),
        patch.object(server.webbrowser, "open") as default,
    ):
        server.serve_viewer(
            Mock(), ["A"], True, quiet=True, opener=lambda url: called.set()
        )
    assert called.is_set()
    default.assert_not_called()


def test_show_html(fake: FakeBrowser, tmp_path: Path) -> None:
    page = tmp_path / "my chart.html"
    page.write_text("<p>chart</p>", encoding="utf-8")
    result = runner.invoke(app, ["--no-config", "show", str(page)])
    assert result.exit_code == 0, result.output
    assert fake.urls() == [page.resolve().as_uri()]
    fake.fail("broken")
    assert runner.invoke(app, ["--no-config", "show", str(page)]).exit_code == 1


def test_capabilities(fake: FakeBrowser) -> None:
    def available() -> bool:
        result = runner.invoke(app, ["--no-config", "capabilities", "--json"])
        report = json.loads(result.stdout)
        assert report["panes"] == ["rex", "herdr", "iterm2"]
        return bool(report["html_panes"]["terminal-browser"]["available"])

    assert available()
    with patch.object(browser.shutil, "which", return_value=None):
        assert not available()


def test_skill_names_existing_controls() -> None:
    """Agents operate the viewer through the IDs that the skill documents."""
    root = Path(__file__).resolve().parents[3]
    skill = (root / "skills/termseries/SKILL.md").read_text(encoding="utf-8")
    viewer = root / "src/termseries/browser/assets/viewer.html"
    page = viewer.read_text(encoding="utf-8")
    for name in ("mode", "chart"):
        assert f'id="{name}"' in page
        assert f"#{name}" in skill or f"'{name}'" in skill
