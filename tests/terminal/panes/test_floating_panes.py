"""Floating pane CLI checks and an opt-in lifecycle test in a disposable Rex session."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image
from typer.testing import CliRunner

from termseries import app
from termseries.terminal.panes import rex
from termseries.terminal.panes import rex_chart as chart
from termseries.terminal.panes import session as panes

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = "block:abcd"


def test_reject_stale_origin_before_fetch():
    with patch.object(panes, "_origin", side_effect=RuntimeError("stale")):
        result = CliRunner().invoke(app, ["--floating", "yahoo", "AAPL"])
    assert result.exit_code == 2 and "stale" in result.output


def test_auto_rejects_non_rex_origin():
    with patch.object(panes, "_origin", return_value=("herdr", "w1:p2")):
        result = CliRunner().invoke(app, ["--floating", "yahoo", "AAPL"])
    assert result.exit_code == 2 and "herdr" in result.output


@pytest.mark.parametrize("host", ["herdr", "iterm2"])
def test_split_hosts_reject_toggle_before_contacting_terminal(host):
    with patch.object(panes, "_origin") as origin:
        result = CliRunner().invoke(
            app, ["--no-config", "--pane", host, "pane", "toggle"]
        )
    origin.assert_not_called()
    assert result.exit_code == 2 and "require Rex" in result.output


def test_herdr_split_preview():
    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--pane",
            "herdr",
            "--output",
            "pane",
            "--split",
            "below",
            "--ratio",
            "fit",
            "--dry-run",
            "yahoo",
            "AAPL",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["pane"] == {
        "host": "herdr",
        "split": "below",
        "size": 50,
        "new": False,
    }


def test_floating_overrides_config_output(tmp_path):
    path = tmp_path / "config"
    path.write_text("OUTPUT=inline\nPANE=rex\n")
    result = CliRunner().invoke(
        app, ["--config", str(path), "--floating", "--dry-run", "yahoo", "AAPL"]
    )
    report = json.loads(result.stdout)
    assert report["output"] == "pane" and report["pane"]["host"] == "rex"


def test_floating_preview_and_toggle():
    with patch.object(panes, "_origin") as origin:
        result = CliRunner().invoke(
            app, ["--dry-run", "--floating", "--new-pane", "yahoo", "AAPL"]
        )
        origin.assert_not_called()
    report = json.loads(result.stdout)
    assert report["output"] == "pane"
    assert report["pane"] == {"host": "auto", "floating": True, "new": True}
    with patch.object(chart, "toggle", return_value="normal") as toggle:
        result = CliRunner().invoke(app, ["--pane", "rex", "pane", "toggle"])
        toggle.assert_called_once_with("rex")
        assert result.exit_code == 0 and "normal" in result.output


@pytest.mark.parametrize(
    "flags",
    [
        ["--pane", "herdr"],
        ["--pane", "iterm2"],
        ["--split", "above"],
        ["--pane-size", "45"],
        ["--output", "inline"],
    ],
)
def test_incompatible_floating_options(flags):
    result = CliRunner().invoke(
        app, ["--dry-run", "--floating", *flags, "yahoo", "AAPL"]
    )
    assert result.exit_code == 2


@pytest.mark.skipif(os.name != "posix", reason="POSIX file locks")
@pytest.mark.parametrize("confirm", [True, False])
def test_unconfirmed_layer_rolls_back(tmp_path, monkeypatch, confirm):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(panes, "_directory", lambda: tmp_path)

    def create(cmd):
        return {"token": json.loads(cmd[-1])["token"]}

    with (
        patch.object(chart, "query", side_effect=create),
        patch.object(chart, "run") as rollback,
        patch.object(panes, "_wait_for_viewer", return_value=b"800 400"),
        patch.object(panes, "_send", return_value=b"1"),
    ):
        with ExitStack() as stack:
            layer = chart.Layer(stack)
            assert layer("rex", ORIGIN, b"size") == b"800 400"
            with pytest.raises(RuntimeError, match="changed"):
                layer("rex", "block:123", b"chart")
            if confirm:
                with patch.object(
                    chart, "query", return_value={"token": layer.created}
                ):
                    assert layer("rex", ORIGIN, b"chart") == b"1"
        if confirm:
            rollback.assert_not_called()
        else:
            assert json.loads(rollback.call_args.args[0][-1])["operation"] == "rollback"


@pytest.mark.skipif(
    os.getenv("TERMSERIES_TEST_REX") != "1", reason="Needs a local Rex server"
)
def test_rex_floating_lifecycle(tmp_path):
    """Run the real CLI inside its own shell, never the user's focused session."""

    def call(*args):
        return json.loads(
            subprocess.check_output([rex.executable(), *args], timeout=15)
        )

    # Keep one origin alive and run each request as a child of that same shell.
    worker = """
import subprocess, sys, time
from pathlib import Path
while True:
    if Path("request").exists():
        requests = Path("request").read_text().splitlines()
        Path("request").unlink()
        jobs = [subprocess.Popen([sys.executable, "-m", "termseries", "--no-config",
                *(["pane","toggle"] if line=="toggle"
                  else ["--floating",*line.split()])],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in requests]
        Path("log").write_text("".join(job.communicate()[0] for job in jobs))
        Path("done").touch()
    time.sleep(.05)
"""
    sample = tmp_path / "sensors.csv"
    sample.write_bytes((ROOT / "docs/assets/sensors.csv").read_bytes())
    created = call(
        "new",
        "--json",
        "--shell=none",
        "--cwd",
        str(tmp_path),
        "--",
        sys.executable,
        "-c",
        worker,
    )
    session = created["session_id"]
    block = created["initial_windows"][0]["block_ids"][0]
    state = Path.home() / ".cache/termseries/rex" / f"{block}.json"
    sockets = set()

    def request(text):
        done = tmp_path / "done"
        done.unlink(missing_ok=True)
        pending = tmp_path / "pending"
        pending.write_text(text, encoding="utf-8")
        pending.rename(tmp_path / "request")
        deadline = time.monotonic() + 20
        while not done.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert done.exists(), "Rex test worker timed out"
        log = (tmp_path / "log").read_text(encoding="utf-8")
        if text == "toggle":
            assert log.strip() in {"minimized", "normal"}, log
        else:
            assert log.count("Sent chart to rex pane.") == len(text.splitlines()), log

    def snapshot():
        window = call("session", "inspect", session, "--json")["windows"][0]
        assert window["focused_block_id"] == block
        return window["layers"]

    def api(method, **kwargs):
        return call(
            "api", "call", "-s", session, "session." + method, json.dumps(kwargs)
        )

    def viewer():
        layers = snapshot()
        assert len(layers) == 2 and layers[0] == tiles
        layer = layers[1]
        record = json.loads(state.read_text(encoding="utf-8"))
        sockets.add(panes._directory() / record["token"])
        assert layer["kind"] == "floating"
        assert layer["layer_id"] == record["layer"]
        assert layer["layout"]["block_id"] == record["block"]
        return layer

    try:
        (tiles,) = snapshot()
        request("csv sensors.csv --last auto")
        first = viewer()
        assert first["bounds"] == [0, 0.6, 1, 0.4]
        sample.rename(tmp_path / "other.csv")
        for _ in range(3):
            for expected in ["minimized", "normal"]:
                request("toggle")
                layer = viewer()
                assert layer.get("state", "normal") == expected
                assert layer["layer_id"] == first["layer_id"]
        request("--mode indexed csv other.csv --last auto")
        assert viewer()["layer_id"] == first["layer_id"]
        assert len(sockets) == 1
        bounds = [0, 0.4, 1, 0.6]
        api("resize_layer", layer_id=first["layer_id"], bounds=bounds)
        assert viewer()["bounds"] == bounds
        args = {"columns": 100, "rows": 32, "cell_width_px": 10, "cell_height_px": 20}
        call(
            "block",
            "call",
            "-b",
            first["layout"]["block_id"],
            "resize",
            json.dumps(args),
        )
        time.sleep(0.6)
        assert panes._send(next(iter(sockets)), b"size") == b"1000 640"
        api("close_layer", layer_id=first["layer_id"])
        assert snapshot() == [tiles]
        request("csv other.csv --last auto\n--mode indexed csv other.csv --last auto")
        assert viewer()["layer_id"] != first["layer_id"]
        previous = viewer()
        request("--pane rex --new-pane csv other.csv --last auto")
        layers = snapshot()
        assert len(layers) == 3 and layers[0] == tiles
        newest = json.loads(state.read_text())
        sockets.add(panes._directory() / newest["token"])
        latest = next(item for item in layers if item["layer_id"] == newest["layer"])
        assert latest["bounds"] != previous["bounds"]
        request("toggle")
        assert (
            next(item for item in snapshot() if item["layer_id"] == newest["layer"])[
                "state"
            ]
            == "minimized"
        )
        request("csv other.csv --last auto")
        assert len(snapshot()) == 3
        assert json.loads(state.read_text())["token"] == newest["token"]
        saved = tmp_path / "saved.png"
        Image.new("RGB", (50, 20), "blue").save(saved)
        request("--new-pane show saved.png")
        saved.unlink()
        third = json.loads(state.read_text())
        sockets.add(panes._directory() / third["token"])
        assert len(snapshot()) == 4 and len(third["previous"]) == 2
        api("close_layer", layer_id=third["layer"])
        request("toggle")
        assert (
            next(item for item in snapshot() if item["layer_id"] == newest["layer"])[
                "state"
            ]
            == "minimized"
        )
        api("close_layer", layer_id=newest["layer"])
        request("csv other.csv --last auto")
        assert viewer()["layer_id"] == previous["layer_id"]
        assert not list(tmp_path.glob("*.png"))
    finally:
        subprocess.run(
            [rex.executable(), "session", "kill", session], check=True, timeout=10
        )
        state.unlink(missing_ok=True)
        state.with_suffix(".lock").unlink(missing_ok=True)
        for address in sockets:
            address.unlink(missing_ok=True)
