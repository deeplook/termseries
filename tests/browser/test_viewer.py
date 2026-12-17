"""Offline viewer configuration and source-data retention."""

import json
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from termseries.browser import render_html
from termseries.cli import app
from tests.browser.support import needs_plotly


@pytest.fixture(scope="module")
def series():
    return {
        name: [
            (
                datetime(2023, 1, 1, tzinfo=timezone.utc) + timedelta(days=i * 30),
                float(base + i),
            )
            for i in range(15)
        ]
        for name, base in [("A", 10), ("B", 20)]
    }


@pytest.fixture(scope="module")
def viewer(series):
    pytest.importorskip("plotly")
    return render_html(series, (4, 2), "15mo", controls=True)


def views(html):
    return json.loads(html.split("const views=", 1)[1].split(";const errors=", 1)[0])


def test_offline_controls_and_advanced_views(viewer):
    assert 'id="controls"' in viewer
    assert "Plotly.react" in viewer
    assert '<script src="https://cdn.plot.ly' not in viewer
    configs = [json.loads(key) for key in views(viewer)]
    assert {key[0] for key in configs} >= {
        "absolute",
        "seasonal",
        "rank",
        "ridge",
        "aligned",
    }
    assert ["rank", "", "", "", "curved", "step-mid", ""] in configs
    assert ["ridge", "quarter", "returns", "overlay", "", "", ""] in configs


def test_seasonal_input_stays_original(series, viewer):
    absolute = views(viewer)['["absolute","","","","","",""]']
    assert absolute["data"][0]["x"][0].startswith("2023")
    seasonal = views(viewer)['["seasonal","year","","","","",""]']
    assert seasonal["data"][0]["x"][0].startswith("2000")
    assert series["A"][0][0].year == 2023


@needs_plotly
def test_script_delimiters_escaped(series):
    malicious = "</script><script>alert(1)</script>"
    html = render_html({malicious: series["A"]}, (4, 2), "15mo", controls=True)
    payload = html.split("const views=", 1)[1]
    assert malicious not in payload
    assert "\\u0026lt;/script\\u0026gt;" in payload
    assert "Rank mode requires at least two series." in html


@pytest.mark.parametrize(
    "args", [["--controls"], ["--backend", "plotly", "--controls", "--html-fragment"]]
)
def test_invalid_cli_combinations(args):
    result = CliRunner().invoke(app, [*args, "yahoo", "A"])
    assert result.exit_code != 0
    assert "--controls requires" in result.output


@needs_plotly
def test_cli_retains_original_seasonal_data(monkeypatch, series):
    import termseries.browser as browser
    import termseries.cli as cli

    render = Mock(return_value="<html></html>")
    monkeypatch.setattr(cli, "fetch_yahoo_series", lambda *args, **kwargs: series)
    monkeypatch.setattr(browser, "render_html", render)
    monkeypatch.setattr(browser, "output_html", Mock())
    result = CliRunner().invoke(
        app,
        ["--backend", "plotly", "--controls", "--mode", "seasonal", "yahoo", "A", "B"],
    )
    assert result.exit_code == 0, result.output
    assert render.call_args.args[0] == series
    assert render.call_args.kwargs["controls"] is True
    assert render.call_args.kwargs["cycle"] == "year"


def test_fragment_rejected(series):
    with pytest.raises(ValueError, match="full HTML"):
        render_html(series, (4, 2), "15mo", controls=True, html_fragment=True)


def test_palette_and_series_controls(viewer):
    assert 'id="colors"' in viewer
    assert 'id="series"' in viewer
    assert "<option>Set2</option>" in viewer
    assert "const palettes=" in viewer
    assert 'const seriesNames=["A", "B"]' in viewer
    for key, figure in views(viewer).items():
        mode = json.loads(key)[0]
        assert len(figure["viewer_sources"]) == len(figure["data"])
        assert all(owners for owners in figure["viewer_sources"])
        if mode == "relative":
            assert figure["viewer_sources"] == [["A", "B"]]
        if mode == "ridge":
            assert figure["viewer_sources"][0] == figure["viewer_sources"][1]


def test_seasonal_palette_uses_distinct_curve_colors(viewer):
    figures = views(viewer)
    seasonal = figures['["seasonal","year","","","","",""]']
    assert seasonal["viewer_color_indices"] == list(range(len(seasonal["data"])))
    # Two years per source ticker use different indices even for the same owner.
    assert seasonal["viewer_sources"][0] == seasonal["viewer_sources"][1]
    assert seasonal["viewer_color_indices"][0] != seasonal["viewer_color_indices"][1]
    assert seasonal["data"][0]["line"]["color"] != seasonal["data"][1]["line"]["color"]
    ridge = figures['["ridge","year","raw","overlay","","",""]']
    by_source = {}
    for owners, index in zip(
        ridge["viewer_sources"], ridge["viewer_color_indices"], strict=True
    ):
        by_source.setdefault(owners[0], set()).add(index)
    assert all(len(indices) == 1 for indices in by_source.values())
    assert "palette[colorIndex%palette.length]" in re.sub(r"\s+", "", viewer)


@needs_plotly
def test_live_export_prepares_no_views(series, monkeypatch):
    import termseries.browser.viewer as module

    prepare = Mock(side_effect=AssertionError("Live views must be on demand"))
    monkeypatch.setattr(module, "prepare_view", prepare)
    html = render_html(series, (4, 2), "2y", controls=True, live=True)
    assert views(html) == {}
    prepare.assert_not_called()
    assert re.search(r"fetch\(\s*'/view\?'", html)


@needs_plotly
def test_live_source_inputs_differ_from_output_series(series):
    inputs = ["/tmp/My Readings.csv:temp,humidity"]
    html = render_html(
        series,
        (4, 2),
        "2y",
        controls=True,
        live=True,
        source="csv",
        source_inputs=inputs,
    )
    assert 'const source="csv"' in html
    assert 'const sourceInputs=["/tmp/My Readings.csv:temp,humidity"]' in html
    assert re.search(r"items:\s*JSON\.stringify\(sourceInputs\)", html)
    assert "source_inputs" not in views(html)


def test_live_viewer_embeds_reload_interval(series):
    pytest.importorskip("plotly")
    html = render_html(
        series, (4, 1), "1y", controls=True, live=True, reload_interval=60
    )
    assert '"reload_interval": 60' in html
    assert 'id="auto-reload"' in html
