"""Exercise the CLI without touching a user's terminal sessions."""

import base64
import json
import math
import os
import re
import select
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from termseries.cli import app
from termseries.terminal.panes import session as panes
from termseries.terminal.panes import viewer as pane_viewer
from termseries.terminal.panes.chart import PaneChart
from termseries.terminal.panes.session import PaneOptions
from tests.cli.support import runner


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in (
        "SSH_CONNECTION",
        "SSH_CLIENT",
        "REX_BLOCK",
        "HERDR_PANE_ID",
        "ITERM_SESSION_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    Path("sample.csv").write_text(
        "time,x\n2026-01-01,3\n2026-01-02,4\n", encoding="utf-8"
    )
    Image.new("RGB", (40, 20), "red").save("saved chart.png")


SOURCE = ["csv", "sample.csv", "--last", "max"]


def test_pane_success_writes_only_requested_metadata():
    existing = Path("termseries_nog53vql.png")
    existing.write_bytes(b"keep")
    before = set(Path.cwd().iterdir())
    with patch.object(panes, "display", return_value="rex"):
        for flags in ([], ["--new-pane"]):
            result = runner.invoke(
                app,
                [
                    "--no-config",
                    "--output",
                    "pane",
                    *flags,
                    "--metadata",
                    "receipt.json",
                    *SOURCE,
                ],
            )
            assert result.exit_code == 0, result.output
            assert "Wrote plot" not in result.output
            assert json.loads(Path("receipt.json").read_text())["output"] == "pane"
    assert set(Path.cwd().iterdir()) == before | {Path.cwd() / "receipt.json"}
    assert existing.read_bytes() == b"keep"


def test_pane_fallback_keeps_png_and_receipt():
    result = runner.invoke(
        app, ["--no-config", "--output", "pane", "--metadata", "receipt.json", *SOURCE]
    )
    assert result.exit_code == 0, result.output
    assert "Could not display" in result.stderr
    path = Path(json.loads(Path("receipt.json").read_text())["output"])
    with Image.open(path) as image:
        assert image.format == "PNG"
        image.verify()


def test_explicit_show_no_origin():
    result = runner.invoke(app, ["show", "saved chart.png"])
    assert result.exit_code == 1
    assert "Could not display" in result.stderr


def test_show_rejects_non_png():
    with patch.object(panes, "display") as display:
        result = runner.invoke(app, ["show", "sample.csv"])
    assert result.exit_code == 2
    display.assert_not_called()


def test_show_sends_original_bytes():
    with patch.object(panes, "display", return_value="rex") as display:
        result = runner.invoke(app, ["--pane", "rex", "show", "saved chart.png"])
    assert result.exit_code == 0, result.output
    display.assert_called_once_with(
        Path("saved chart.png").read_bytes(), PaneOptions("rex"), chart=None
    )


@pytest.mark.parametrize(
    "flags",
    [
        ["--pane", "rex"],
        ["--split", "above"],
        ["--output", "pane", "--pane-size", "100"],
        ["--output", "pane", "--pane-size", "0"],
        ["--output", "pane", "--split", "sideways"],
        ["--output", "pane", "--pane", "unknown"],
        ["--output", "pane", "--interactive"],
        ["--output", "pane", "--backend", "plotly", "--floating"],
        ["--output", "pane", "--protocol", "kitty"],
    ],
)
def test_bad_flags(flags):
    with patch.object(panes, "display") as display:
        result = runner.invoke(app, ["--no-config", *flags, *SOURCE])
    assert result.exit_code == 2, result.output
    display.assert_not_called()


def test_preview_does_not_open_pane():
    with patch.object(panes, "display") as display:
        result = runner.invoke(
            app, ["--no-config", "--dry-run", "--output", "pane", *SOURCE]
        )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["output"] == "pane"
    display.assert_not_called()
    assert not list(Path.cwd().glob("termseries_*.png"))


@pytest.mark.skipif(os.name != "posix", reason="Local POSIX terminals")
def test_origin_and_launch(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("REX_BLOCK", "block:123")
    monkeypatch.setenv("ITERM_SESSION_ID", "w1t0p0:ABC")
    with (
        patch.object(panes, "lineage", return_value=[101, 100]),
        patch.object(panes.rex, "processes", return_value={100}),
    ):
        assert panes._origin("auto") == ("rex", "block:123")
    assert panes._origin("iterm2") == ("iterm2", "ABC")
    with patch(
        "subprocess.run", return_value=subprocess.CompletedProcess([], 0)
    ) as run:
        panes._launch("rex", "block:123", Path("socket"), PaneOptions())
        command = run.call_args.args[0]
        assert (
            command[command.index("-s") + 1]
            == command[command.index("-b") + 1]
            == "block:123"
        )
        assert "--focus=false" in command
        assert command[command.index("--split") + 1] == "below"
        assert command[command.index("--ratio") + 1] == "50"
        panes._launch("iterm2", "ABC", Path("socket"), PaneOptions())
        command = run.call_args.args[0]
        assert command[-2] == "ABC"
        assert "ABC" not in command[2]
        assert "unique ID" in command[2]
        assert "split horizontally" in command[2]
        panes._launch("iterm2", "ABC", Path("socket"), PaneOptions(split="right"))
        assert "split vertically" in run.call_args.args[0][2]
        with pytest.raises(RuntimeError, match="50%"):
            panes._launch("iterm2", "ABC", Path("socket"), PaneOptions(percent=35))
    monkeypatch.setenv("SSH_CONNECTION", "remote")
    with pytest.raises(RuntimeError):
        panes._origin("auto")


@pytest.mark.skipif(os.name != "posix", reason="Unix sockets")
@pytest.mark.parametrize(
    "kind,escape",
    [("rex", b"\x1b_G"), ("herdr", b"\x1b_G"), ("iterm2", b"\x1b]1337;File=")],
)
def test_real_viewer_reuse(kind, escape, monkeypatch):
    monkeypatch.setattr(panes, "_origin", lambda _: (kind, "test"))
    processes = []

    def launch(host, origin, address, pane):
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "termseries.terminal.panes.viewer",
                    host,
                    str(address),
                ],
                stdout=subprocess.PIPE,
                env={
                    **os.environ,
                    "COLUMNS": "73",
                    "LINES": "29",
                    "TEXTUAL_CELL_WIDTH": "10",
                    "TEXTUAL_CELL_HEIGHT": "20",
                    "PYTHONPATH": str(Path(panes.__file__).resolve().parents[3]),
                },
            )
        )

    monkeypatch.setattr(panes, "_launch", launch)
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        monkeypatch.setattr(panes, "_directory", lambda: Path(directory))
        try:
            assert panes.pane_size(PaneOptions()) == (730, 580)
            for color in ("red", "blue"):
                Image.new("RGB", (730, 580), color).save("test.png")
                assert (
                    panes.display(
                        Path("test.png").read_bytes(),
                        chart=sample_chart() if color == "blue" else None,
                    )
                    == kind
                )
        finally:
            for process in processes:
                process.terminate()
                stdout, _ = process.communicate(timeout=10)
        assert len(processes) == 1
        assert stdout.count(escape) == 2
        placement = (
            b"c=73,r=29,C=1"
            if kind in ("rex", "herdr")
            else b"width=73;height=29;preserveAspectRatio=0"
        )
        assert stdout.count(placement) == 1
        assert not stdout.endswith(b"\n")


def test_fit_measures_destination_and_uses_every_row(monkeypatch):
    monkeypatch.setenv("COLUMNS", "180")
    monkeypatch.setenv("LINES", "50")
    with (
        patch.object(panes, "pane_size", return_value=(720, 960)) as measure,
        patch.object(panes, "display", return_value="rex") as display,
    ):
        result = runner.invoke(
            app,
            [
                "--no-config",
                "--output",
                "pane",
                "--pane",
                "rex",
                "--ratio",
                "fit",
                *SOURCE,
            ],
        )
    assert result.exit_code == 0, result.output
    measure.assert_called_once_with(PaneOptions("rex"))
    display.assert_called_once()
    png, target = display.call_args.args
    assert target == PaneOptions("rex")
    with Image.open(BytesIO(png)) as image:
        assert image.size == (720, 960)
    assert not list(Path.cwd().glob("termseries_*.png"))
    snapshot = display.call_args.kwargs["chart"]
    assert isinstance(snapshot, PaneChart)
    assert "figsize" not in snapshot.options
    with Image.open(
        BytesIO(PaneChart.decode(snapshot.encode()).render(930, 480))
    ) as resized:
        assert resized.size == (930, 480)


def test_failed_measurement_saves_chart_without_second_launch():
    with (
        patch.object(panes, "pane_size", side_effect=RuntimeError("no viewer")),
        patch.object(panes, "display") as display,
    ):
        result = runner.invoke(
            app, ["--no-config", "--output", "pane", "--ratio", "fit", *SOURCE]
        )
    assert result.exit_code == 0, result.output
    assert "no viewer" in result.stderr
    display.assert_not_called()
    (chart,) = Path.cwd().glob("termseries_*.png")
    with Image.open(chart) as image:
        image.verify()


def test_multiple_chart_commands_preserve_original_viewer():
    viewers = []

    def sent(png, options, *, chart):
        viewers.append(options.viewer_key("rex", "block:test"))
        return "rex"

    with patch.object(panes, "display", side_effect=sent):
        for flags in ([], ["--new-pane"], ["--new-pane"], ["--reuse-pane"]):
            result = runner.invoke(
                app, ["--no-config", *flags, "show", "saved chart.png"]
            )
            assert result.exit_code == 0, result.output
    assert len(set(viewers)) == 3
    assert viewers[0] == viewers[-1]


def test_fit_in_new_split_targets_same_viewer():
    with (
        patch.object(panes, "pane_size", return_value=(480, 320)) as measure,
        patch.object(panes, "display", return_value="rex") as display,
    ):
        result = runner.invoke(
            app,
            [
                "--no-config",
                "--output",
                "pane",
                "--ratio",
                "fit",
                "--new-pane",
                "--split",
                "above",
                "--pane-size",
                "30",
                *SOURCE,
            ],
        )
    assert result.exit_code == 0, result.output
    target = measure.call_args.args[0]
    assert target == PaneOptions(split="above", percent=30, new=True)
    assert display.call_args.args[1] is target


def test_pane_preferences_and_overrides():
    Path(".termseries.env").write_text(
        "PANE=rex\nSPLIT=left\nPANE_SIZE=32\nNEW_PANE=yes\n", encoding="utf-8"
    )
    with patch.object(panes, "display", return_value="rex") as display:
        result = runner.invoke(app, ["show", "saved chart.png"])
        assert result.exit_code == 0, result.output
        assert display.call_args.args[1] == PaneOptions("rex", "left", 32, new=True)
    result = runner.invoke(
        app,
        [
            "--dry-run",
            "--output",
            "pane",
            "--split",
            "right",
            "--pane-size",
            "65",
            "--reuse-pane",
            *SOURCE,
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["pane"] == {
        "host": "rex",
        "split": "right",
        "size": 65,
        "new": False,
    }


def sample_chart():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 2, tzinfo=timezone.utc)
    return PaneChart(
        {"one": [(start, 2.0), (end, 5.0)]},
        "sample",
        {"mode": "indexed", "xlim": (start, end), "title": "Local chart"},
    )


@pytest.mark.skipif(os.name != "posix", reason="Requires a pseudo-terminal")
def test_rex_resize_renders_fresh_png():
    import fcntl
    import struct
    import termios

    master, slave = os.openpty()

    def resize(cols, rows):
        fcntl.ioctl(
            slave,
            termios.TIOCSWINSZ,
            struct.pack("HHHH", rows, cols, cols * 10, rows * 20),
        )

    def read_image():
        output = bytearray()
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                output.extend(os.read(master, 65536))
                if re.search(rb"m=0;[^\x1b]+\x1b\\", output):
                    chunks = re.findall(rb"m=[01];([^\x1b]+)\x1b\\", output)
                    return base64.b64decode(b"".join(chunks))
        pytest.fail(f"Missing Kitty image: {output[:160]!r}")

    resize(80, 24)
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "socket"
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "termseries.terminal.panes.viewer",
                "rex",
                str(address),
            ],
            stdout=slave,
            stdin=slave,
            env={
                **os.environ,
                "PYTHONPATH": str(Path(panes.__file__).resolve().parents[3]),
            },
        )
        try:
            deadline = time.monotonic() + 10
            while not address.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            # Rex can finish laying out the split while the CLI renders.
            assert panes._send(address, b"size") == b"800 480"
            original = sample_chart().render(800, 480)
            resize(64, 30)
            payload = b"chart:" + sample_chart().encode() + b"\n" + original
            # Drain the terminal while the viewer writes the first frame.
            with ThreadPoolExecutor(max_workers=1) as pool:
                sent = pool.submit(panes._send, address, payload)
                with Image.open(BytesIO(read_image())) as image:
                    assert image.size == (640, 600)
                assert sent.result() == b"1"
            resize(48, 36)
            with Image.open(BytesIO(read_image())) as image:
                assert image.size == (480, 720)
                assert image.convert("RGB").getcolors(maxcolors=3) is None
            resize(92, 20)
            with Image.open(BytesIO(read_image())) as image:
                assert image.size == (920, 400)
        finally:
            process.terminate()
            process.wait(timeout=10)
            os.close(slave)
            os.close(master)


def test_chart_snapshot_keeps_alignment_and_gaps():
    chart = sample_chart()
    start, end = chart.options["xlim"]
    chart.options.update(mode="aligned", align={"one": start}, show_legend=False)
    chart.series["one"].insert(1, (start + (end - start) / 2, float("nan")))
    restored = PaneChart.decode(chart.encode())
    assert restored.options == chart.options
    assert restored.series["one"][0] == (start, 2.0)
    assert restored.series["one"][-1] == (end, 5.0)
    assert math.isnan(restored.series["one"][1][1])


def test_matching_first_frame_skips_second_render():
    chart = sample_chart()
    png = Path("saved chart.png").read_bytes()
    grid = os.terminal_size((4, 1))
    with (
        patch.object(pane_viewer, "_pixels", return_value=(40, 20)),
        patch.object(pane_viewer, "_draw") as draw,
        patch.object(chart, "render") as render,
    ):
        assert pane_viewer._present("rex", png, chart, grid) == png
    render.assert_not_called()
    draw.assert_called_once_with("rex", png, grid)


@pytest.mark.parametrize("reply", [b"invalid", b"0 20", b"50000 50000", b"1 2 3"])
def test_invalid_pane_size_reply(reply):
    with (
        patch.object(panes, "_origin", return_value=("rex", "test")),
        patch.object(panes, "_request", return_value=reply),
        pytest.raises(RuntimeError, match="Invalid pane dimensions"),
    ):
        panes.pane_size(PaneOptions())


def test_missing_pane_acknowledgement(small_png):
    with (
        patch.object(panes, "_origin", return_value=("rex", "test")),
        patch.object(panes, "_request", return_value=b"0"),
        pytest.raises(RuntimeError, match="did not confirm"),
    ):
        panes.display(small_png)


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (subprocess.TimeoutExpired("osascript", 15), "Automation permissions"),
        (subprocess.CompletedProcess([], 1, stderr="denied"), "denied"),
    ],
)
def test_iterm_launch_failure(failure, error, tmp_path):
    with (
        patch.object(panes.subprocess, "run", side_effect=[failure]),
        pytest.raises(RuntimeError, match=error),
    ):
        panes._launch("iterm2", "abc", tmp_path / "socket", PaneOptions())


def test_wait_for_missing_viewer_is_bounded(tmp_path):
    with (
        patch.object(panes, "time") as clock,
        patch.object(panes, "_send", return_value=None) as send,
        pytest.raises(RuntimeError, match="Timed out waiting for the rex pane"),
    ):
        clock.monotonic.side_effect = [0, 1, 10]
        panes._wait_for_viewer(tmp_path / "socket", b"size", "rex")
    send.assert_called_once()
