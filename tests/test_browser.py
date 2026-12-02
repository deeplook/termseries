"""Optional browser rendering contracts and CLI integration."""

from __future__ import annotations

import builtins
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import Result
from typer.testing import CliRunner

from termseries.browser import build_figure, output_html, render_html, require_plotly
from termseries.cli import app
from termseries.gaps import apply_gaps

START = datetime(2026, 10, 25, tzinfo=timezone.utc)
DATA = {"Sensor": [(START + timedelta(hours=h), float(h + 1)) for h in (0, 1, 2, 8)]}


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


@pytest.mark.parametrize("gaps,missing", [("connect", 0), ("show", 1), ("7h", 0)])
def test_gap_policy(gaps: str, missing: int) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(apply_gaps(DATA, gaps), (4, 1), "1d")
    assert list(fig.data[0].y).count(None) == missing
    assert fig.data[0].connectgaps is False


@pytest.mark.parametrize(
    "mode", ["absolute", "indexed", "returns", "drawdown", "delta", "cumulative", "log"]
)
def test_modes(mode: str) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d", mode=mode)
    assert len(fig.data[0].y) == (3 if mode in ("returns", "delta") else 4)
    assert fig.layout.yaxis.type == ("log" if mode == "log" else "linear")


def test_missing_math_values_do_not_connect() -> None:
    pytest.importorskip("plotly")
    data = {
        "A": [
            (START, 1),
            (START + timedelta(hours=1), math.nan),
            (START + timedelta(hours=2), 3),
        ]
    }
    fig = build_figure(data, (4, 1), "1d")
    assert list(fig.data[0].y) == [1, None, 3]


def test_relative_date_join() -> None:
    pytest.importorskip("plotly")
    fig = build_figure(
        {"A": DATA["Sensor"], "B": DATA["Sensor"]}, (4, 1), "1d", mode="relative"
    )
    assert list(fig.data[0].y) == [1]


def test_html_is_self_contained_and_escapes_labels() -> None:
    pytest.importorskip("plotly")
    html = render_html(
        DATA,
        (4, 1),
        "1d",
        title="</script><script>alert(1)</script>",
        tz="Europe/Berlin",
    )
    assert "Plotly.newPlot" in html
    assert '<script src="' not in html
    assert "</script><script>alert(1)</script>" not in html
    assert (
        build_figure(DATA, (4, 1), "1d", tz="Europe/Berlin").layout.meta["timezone"]
        == "Europe/Berlin"
    )
    assert "plotly_relayout" in html


def test_html_uses_explicit_pixel_dimensions() -> None:
    pytest.importorskip("plotly")
    html = render_html(DATA, (16, 9), "1d", pixel_size=(1920, 1080))
    assert "width:1920px" in html
    assert "height:1080px" in html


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


def test_output_file_and_failed_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "chart.html"
    with patch("termseries.browser.webbrowser.open", return_value=False):
        output_html(
            "<html>test</html>",
            ["A"],
            (4, 1),
            "1d",
            output=str(path),
            open_browser=True,
        )
    assert path.read_text() == "<html>test</html>"
    assert "manually" in capsys.readouterr().err


def test_utc_geometry_and_requested_bounds() -> None:
    pytest.importorskip("plotly")
    end = START + timedelta(hours=8)
    fig = build_figure(DATA, (4, 1), "1d", tz="Europe/Berlin", xlim=(START, end))
    # Numeric dates are interpreted in the browser timezone by Plotly.js.
    # UTC strings keep geometry independent of the viewing machine's timezone.
    assert fig.data[0].x[0] == "2026-10-25T00:00:00"
    assert tuple(fig.layout.xaxis.range) == (
        "2026-10-25T00:00:00",
        "2026-10-25T08:00:00",
    )
    assert "CEST +0200" in fig.data[0].customdata[0]
    assert "CET +0100" in fig.data[0].customdata[1]


def test_local_zone_is_saved() -> None:
    pytest.importorskip("plotly")
    pytest.importorskip("tzlocal")
    with patch("tzlocal.get_localzone_name", return_value="Asia/Kolkata"):
        fig = build_figure(DATA, (4, 1), "1d", tz="local")
    assert fig.layout.meta["timezone"] == "Asia/Kolkata"
    assert "+0530" in fig.data[0].customdata[0]


def test_seasonal_axis_metadata() -> None:
    pytest.importorskip("plotly")
    from termseries.seasonal import wrap_series

    data = wrap_series(DATA, "7d", tz=timezone.utc)
    fig = build_figure(data, (4, 1), "1d", mode="seasonal", cycle="7d", cycle_count=1)
    assert fig.layout.meta["weekly"] is True
    assert "2000" not in fig.data[0].customdata[0]


@pytest.mark.parametrize(
    "style,shape",
    [
        ("linear", "linear"),
        ("step-pre", "vh"),
        ("step-post", "hv"),
        ("step-mid", "hvh"),
    ],
)
def test_step_shapes(style: str, shape: str) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(apply_gaps(DATA, "show"), (4, 1), "1d", line_style=style)
    assert fig.data[0].line.shape == shape
    assert fig.data[0].y[-2] is None


@pytest.mark.parametrize(
    "width,start,end,zone,minimum",
    [
        (450, "2026-01-01", "2026-04-30", "UTC", 4),
        (230, "2026-01-01", "2026-04-30", "UTC", 4),
        (450, "2026-10-25 00:00", "2026-10-25 02:00", "Europe/Berlin", 4),
    ],
)
def test_adaptive_time_labels(
    width: int, start: str, end: str, zone: str, minimum: int
) -> None:
    """Execute the real tick script: compact, horizontal, responsive, DST-safe."""
    import json
    import shutil
    import subprocess

    from termseries.browser import _TICKS

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to execute the browser tick formatter")
    fixture = {
        "layout": {"meta": {"timezone": zone}, "xaxis": {"title": {"text": "Time"}}},
        "_fullLayout": {"xaxis": {"range": [start, end], "_length": width}},
    }
    harness = (
        "const fixture = " + json.dumps(fixture) + ";\n"
        "fixture.on = () => {};\n"
        "global.document = {getElementById: () => fixture};\n"
        "global.ResizeObserver = class {observe() {}};\n"
        "global.Plotly = {relayout: (_, update) => {\n"
        " console.log(JSON.stringify(update)); return Promise.resolve(); }};\n"
    )
    result = subprocess.run(
        [node, "-e", harness + _TICKS], capture_output=True, text=True, check=True
    )
    update = json.loads(result.stdout)
    labels = update["xaxis.ticktext"]
    assert update["xaxis.tickangle"] == 0
    assert len(labels) >= minimum
    assert all(len(label.split("<br>")[0]) <= 8 for label in labels)
    if zone == "Europe/Berlin":
        assert any("GMT+2" in label for label in labels)
        assert any("GMT+1" in label for label in labels)
    else:
        assert all("2026" not in label and "GMT" not in label for label in labels)


def test_fragment_has_no_document_wrapper() -> None:
    import re
    from html.parser import HTMLParser

    pytest.importorskip("plotly")
    fragments = [render_html(DATA, (16, 9), "1d", html_fragment=True) for _ in range(2)]

    class Tags(HTMLParser):
        names: list[str]
        ids: list[str]

        def __init__(self) -> None:
            super().__init__()
            self.names = []
            self.ids = []

        def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]]
        ) -> None:
            self.names.append(tag)
            attributes = dict(attrs)
            if attributes.get("class") == "plotly-graph-div":
                self.ids.append(str(attributes["id"]))

    parsed = Tags()
    # The bundle is raw script text, not host markup; avoid scanning it as tags.
    markup = re.sub(
        r"<script\b[^>]*>.*?</script\s*>", "", "".join(fragments), flags=re.S
    )
    parsed.feed(markup)
    assert not {"html", "head", "body"}.intersection(parsed.names)
    assert len(parsed.ids) == len(set(parsed.ids)) == 2
    assert all("Plotly.newPlot" in fragment for fragment in fragments)
    assert '<script src="' not in fragments[0]
    assert "56.25cqw" in fragments[0]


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


def _head_style(html: str) -> str:
    return html.split("</head>")[0].split("<head>")[1]


@pytest.mark.parametrize("theme,background", [("dark", "#111"), ("light", "#fff")])
def test_fill_document_covers_viewport(theme: str, background: str) -> None:
    pytest.importorskip("plotly")
    html = render_html(DATA, (4, 1), "1d", fill=True, theme=theme)
    style = _head_style(html)
    assert "html,body{margin:0;height:100%;overflow:hidden;" in style
    assert f"background:{background}}}" in style
    assert "height:100vh; width:100%;" in html
    assert "85vh" not in html and "90vh" not in html


def test_fill_background_matches_chart_paper() -> None:
    pytest.importorskip("plotly")
    import plotly.io as pio
    from plotly.colors import unlabel_rgb

    from termseries.browser import _FILL_BACKGROUND

    dark = unlabel_rgb(pio.templates["plotly_dark"].layout.paper_bgcolor)
    assert _FILL_BACKGROUND["dark"] == "#111" and dark == (17, 17, 17)
    assert pio.templates["plotly_white"].layout.paper_bgcolor == "white"


def test_fill_auto_theme_follows_system() -> None:
    pytest.importorskip("plotly")
    style = _head_style(render_html(DATA, (4, 1), "1d", fill=True))
    assert "background:#fff}" in style
    assert "prefers-color-scheme:dark" in style


def test_fill_fragment_has_no_global_styles() -> None:
    pytest.importorskip("plotly")
    html = render_html(DATA, (4, 1), "1d", fill=True, html_fragment=True)
    assert html.startswith('<div style="width:100%;height:100%;min-width:0">')
    assert "height:100%; width:100%;" in html
    assert "<style" not in html and "<html" not in html and "cqw" not in html


def test_fill_rejects_controls_and_pixel_size() -> None:
    pytest.importorskip("plotly")
    with pytest.raises(ValueError, match="fill"):
        render_html(DATA, (4, 1), "1d", fill=True, controls=True)
    with pytest.raises(ValueError, match="pixel_size"):
        render_html(DATA, (4, 1), "1d", fill=True, pixel_size=(800, 600))


def test_non_fill_output_has_no_fill_markup() -> None:
    pytest.importorskip("plotly")
    default = render_html(DATA, (4, 1), "1d")
    assert "<style" not in default
    assert "max(320px, min(85vh, 25vw))" in default
    assert "90vh" in render_html(DATA, (4, 1), "1d", fit=True)
    assert "cqw" in render_html(DATA, (4, 1), "1d", html_fragment=True)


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
