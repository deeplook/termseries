"""Automation requests must not mix machine output and human status messages."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from termseries.cli import app
from termseries.render import _render_png
from tests.cli.support import runner


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "input.csv"
    path.write_text("timestamp,a,b\n2026-01-01,2,4\n2026-01-02,4,8\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "source,item",
    [
        ("yahoo", "TSLA"),
        ("polymarket", "example"),
        ("hass", "sensor.*"),
        ("csv", "input.csv:a"),
        ("obsidian", "./:weight"),
    ],
)
def test_dry_run_never_fetches_or_writes(local, source, item):
    with (
        patch("termseries.cli.expand_entities", side_effect=AssertionError),
        patch("termseries.cli._detect_unit", side_effect=AssertionError),
        patch("termseries.cli.pipeline._render_once", side_effect=AssertionError),
        patch("requests.sessions.Session.request", side_effect=AssertionError),
        patch("termseries.cli.fetch_csv_series", side_effect=AssertionError),
        patch("termseries.cli.fetch_obsidian_series", side_effect=AssertionError),
    ):
        result = runner.invoke(
            app,
            [
                "--no-config",
                "--dry-run",
                "--metadata",
                "report.json",
                "--output",
                "plot.png",
                source,
                item,
            ],
        )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["source"] == source and payload["status"] == "dry-run"
    assert payload["items"] == [item]
    assert list(local.parent.iterdir()) == [local]


@pytest.mark.parametrize(
    "args",
    [
        ["--mode", "invalid", "yahoo", "TSLA"],
        ["--bad-option"],
        ["--dry-run", "demo"],
        ["--dry-run", "csv", "missing.csv"],
        ["--dry-run", "csv", "input.csv:nope"],
        ["--dry-run", "csv", "input.csv", "--aggregate", "invalid"],
        ["--dry-run", "obsidian", "./"],
        ["--dry-run", "yahoo", "--first", "1mo", "--last", "2mo", "TSLA"],
        ["--metadata", "out.png", "--output", "./out.png", "csv", "input.csv"],
        ["--metadata", "input.csv", "csv", "input.csv"],
        ["--metadata", "report.json", "-i", "csv", "input.csv"],
        ["--metadata", "-", "csv", "input.csv"],
    ],
)
def test_json_usage_errors(local, args):
    result = runner.invoke(
        app, ["--no-config", "--error-format", "json", *args], color=True
    )
    assert result.exit_code == 2, result.output
    assert not result.stdout
    error = json.loads(result.stderr)["error"]
    assert error["exit_code"] == 2 and error["kind"] == "usage" and error["message"]
    assert not Path("report.json").exists()


def test_runtime_error_keeps_json_parseable(local, monkeypatch):
    monkeypatch.setenv("DEBUG", "1")
    Path(".termseries.env").write_text("THEME=invalid", encoding="utf-8")
    result = runner.invoke(
        app, ["--error-format=json", "--metadata", "report.json", "csv", "missing.csv"]
    )
    assert result.exit_code == 1
    assert not result.stdout
    error = json.loads(result.stderr)["error"]
    assert error["kind"] == "runtime" and "missing.csv" in error["message"]
    assert not Path("report.json").exists()


@pytest.mark.parametrize(
    "backend,output",
    [("matplotlib", "chart.png"), ("plotly", "chart.html"), ("matplotlib", "auto")],
)
def test_quiet_metadata(local, backend, output):
    if backend == "plotly":
        pytest.importorskip("plotly")
    result = runner.invoke(
        app,
        [
            "--no-config",
            "-q",
            "--metadata",
            "report.json",
            "--backend",
            backend,
            "--width",
            "600",
            "--height",
            "300",
            "--mode",
            "indexed",
            "--output",
            output,
            "csv",
            "input.csv",
        ],
    )
    assert result.exit_code == 0, result.output
    assert not result.output
    payload = json.loads(Path("report.json").read_text(encoding="utf-8"))
    assert payload["status"] == "success"
    assert payload["backend"] == backend and payload["mode"] == "indexed"
    assert payload["series"] == ["input.a", "input.b"]
    assert (payload["width"], payload["height"]) == (600, 300)
    path = Path(payload["output"])
    if backend == "matplotlib":
        with Image.open(path) as image:
            assert image.size == (600, 300)
    else:
        assert "Plotly.newPlot" in path.read_text(encoding="utf-8")


def test_quiet_binary_stdout(local):
    result = runner.invoke(
        app,
        [
            "--no-config",
            "--quiet",
            "--error-format",
            "json",
            "--output",
            "-",
            "--metadata",
            "meta.json",
            "csv",
            "input.csv",
        ],
    )
    assert result.exit_code == 0
    assert result.stdout_bytes.startswith(b"\x89PNG")
    assert result.stderr == ""
    assert json.loads(Path("meta.json").read_text(encoding="utf-8"))["output"] == "-"


@pytest.mark.parametrize("baseline", ["end", "2026-01-02"])
def test_baseline_preview_and_receipt(local, baseline):
    args = [
        "--no-config",
        "--mode",
        "indexed",
        "--baseline",
        baseline,
        "--output",
        "plot.png",
        "--metadata",
        "plot.json",
        "csv",
        "input.csv",
    ]
    preview = runner.invoke(app, ["--dry-run", *args])
    assert preview.exit_code == 0, preview.output
    assert json.loads(preview.stdout)["baseline"] == baseline
    with patch("termseries.cli._render_png", wraps=_render_png) as render:
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert render.call_args.kwargs["baseline"] == baseline
    assert (
        json.loads(Path("plot.json").read_text(encoding="utf-8"))["baseline"]
        == baseline
    )


@pytest.mark.parametrize(
    ("mode", "baseline"),
    [
        ("absolute", "end"),
        ("indexed", "2026-02-29"),
        ("indexed", "last"),
        ("indexed", "20260102"),
    ],
)
def test_baseline_checked_before_fetch(mode, baseline):
    result = runner.invoke(
        app,
        [
            "--no-config",
            "--mode",
            mode,
            "--baseline",
            baseline,
            "--dry-run",
            "yahoo",
            "AAPL",
        ],
    )
    assert result.exit_code == 2, result.output
    assert "--baseline" in result.output
