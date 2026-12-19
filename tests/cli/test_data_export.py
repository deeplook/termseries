"""``--output data.csv`` and ``--format`` write values instead of a chart."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.cli import app
from tests.cli.support import _plain, runner


@pytest.fixture()
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    text = "timestamp,a,b\n2026-01-01,2,4\n2026-01-02,4,\n"
    (tmp_path / "input.csv").write_text(text, encoding="utf-8")
    return tmp_path


SOURCE = ["csv", "input.csv", "--last", "max"]


def test_csv_file_can_be_read_again(local: Path) -> None:
    with patch("termseries.cli._render_png", side_effect=AssertionError("drawn")):
        result = runner.invoke(app, ["--no-config", "--output", "out.csv", *SOURCE])
    assert result.exit_code == 0, result.output
    assert "out.csv" in result.stderr
    assert (local / "out.csv").read_bytes() == (
        b"time,input.a,input.b\n"
        b"2026-01-01T00:00:00+00:00,2.0,4.0\n"
        b"2026-01-02T00:00:00+00:00,4.0,\n"
    )
    again = ["--no-config", "--format", "csv", "csv", "out.csv", "--last", "max"]
    result = runner.invoke(app, again)
    assert result.stdout.splitlines()[0] == "time,out.input.a,out.input.b"
    assert result.stdout.splitlines()[1].endswith(",2.0,4.0")


@pytest.mark.parametrize("output", [[], ["--output", "-"]])
def test_json_on_stdout(local: Path, output: list[str]) -> None:
    args = ["--no-config", "--mode", "indexed", "--format", "json", *output, *SOURCE]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert (report["mode"], report["x"]) == ("indexed", "time")
    assert [value for _, value in report["series"]["input.a"]] == [100, 200]


def test_format_names_the_type_of_other_files(local: Path) -> None:
    args = ["--no-config", "-q", "--format", "json", "--output", "data.txt", *SOURCE]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert not result.output
    assert json.loads((local / "data.txt").read_text(encoding="utf-8"))["series"]


def test_seasonal_columns_are_cycles(local: Path) -> None:
    (local / "input.csv").write_text("2024-03-01,1\n2025-03-01,2\n", encoding="utf-8")
    args = ["--no-config", "--mode", "seasonal", "--format", "csv", *SOURCE]
    assert runner.invoke(app, args).stdout.splitlines() == [
        "time,input (2024),input (2025)",
        "2000-03-01T00:00:00+00:00,1.0,2.0",
    ]


def test_metadata_and_dry_run(local: Path) -> None:
    args = ["--no-config", "--output", "out.json", "--metadata", "meta.json", *SOURCE]
    assert runner.invoke(app, args).exit_code == 0
    report = json.loads((local / "meta.json").read_text(encoding="utf-8"))
    assert (report["format"], report["backend"], report["width"]) == (
        "json",
        None,
        None,
    )
    preview = runner.invoke(app, ["--no-config", "--dry-run", *args[1:3], *SOURCE])
    assert json.loads(preview.stdout)["format"] == "json"


def test_input_is_not_overwritten(local: Path) -> None:
    before = (local / "input.csv").read_bytes()
    args = ["--no-config", "--mode", "indexed", "--output", "input.csv", *SOURCE]
    result = runner.invoke(app, args)
    assert result.exit_code == 2
    assert "overwrite" in _plain(result.output)
    assert (local / "input.csv").read_bytes() == before


def test_saved_output_and_backend_do_not_matter(local: Path) -> None:
    config = local / "saved.env"
    config.write_text("OUTPUT=pane\nBACKEND=plotly\n", encoding="utf-8")
    args = ["--config", str(config), "--format", "csv", *SOURCE]
    with patch("termseries.browser.require_plotly", side_effect=RuntimeError("none")):
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("time,")


@pytest.mark.parametrize(
    "options",
    [
        ["--format", "csv", "--output", "a.json"],
        ["--format", "csv", "--output", "a.png"],
        ["--format", "csv", "--output", "pane"],
        ["--format", "csv", "--floating"],
        ["--format", "csv", "--interactive"],
        ["--format", "csv", "--gaps", "show"],
        ["--output", "a.csv", "--width", "300"],
        ["--output", "a.csv", "--copy"],
        ["--output", "a.csv", "--backend", "plotly", "--controls"],
        ["--output", "a.csv", "--backend", "plotly", "--open"],
        ["--output", "missing/a.csv"],
    ],
)
def test_rejected(local: Path, options: list[str]) -> None:
    with patch("termseries.cli.fetch_csv_series") as fetch:
        result = runner.invoke(app, ["--no-config", *options, *SOURCE])
    assert result.exit_code == 2, result.output
    fetch.assert_not_called()
    assert [path.name for path in local.iterdir()] == ["input.csv"]


def test_format_needs_a_source(local: Path) -> None:
    result = runner.invoke(app, ["--no-config", "--format", "csv", "capabilities"])
    assert result.exit_code == 2


def test_units_are_not_requested() -> None:
    from tests.cli.support import _FAKE_DATA

    with (
        patch("termseries.cli.expand_entities", return_value=["sensor.a"]),
        patch("termseries.cli._detect_unit", return_value="C"),
        patch("termseries.cli.fetch_hass_series", return_value=_FAKE_DATA),
        patch("termseries.cli.hass_series_units", side_effect=AssertionError),
    ):
        args = ["--no-config", "--format", "csv", "hass", "sensor.a"]
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("time,FAKE\n")


@pytest.mark.skipif(os.name != "posix", reason="needs a POSIX pipe")
def test_reader_may_stop_early(local: Path) -> None:
    rows = "".join(f"{stamp},1\n" for stamp in range(1_700_000_000, 1_700_020_000))
    (local / "input.csv").write_text(rows, encoding="utf-8")
    command = [sys.executable, "-m", "termseries", "--no-config", "-q"]
    process = subprocess.Popen(
        [*command, "--format", "csv", *SOURCE],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout is not None and process.stderr is not None
    assert process.stdout.readline() == b"time,input\n"
    process.stdout.close()
    errors = process.stderr.read()
    process.stderr.close()
    assert (process.wait(timeout=60), errors) == (0, b"")
