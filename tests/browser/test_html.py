"""Portable files, inline fragments and responsive dimensions."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.browser import build_figure, output_html, render_html
from tests.browser.support import DATA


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


def test_auto_html_output_uses_shared_filename(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    name = output_html("<html></html>", ["a.b:temp"], (4, 1), "7d")
    assert name == "termseries_A.B_TEMP_7d_4x1.html"
    assert Path(name).read_text(encoding="utf-8") == "<html></html>"
