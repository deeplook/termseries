"""Pane viewer behavior with scripted client requests and resize events."""

import os
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

import pytest

from termseries.terminal.panes import viewer
from termseries.terminal.panes.chart import PaneChart

GRID = os.terminal_size((80, 24))


def test_grid_uses_terminal_size_fallback():
    with (
        patch.object(viewer.sys, "stdout") as stdout,
        patch("os.get_terminal_size", side_effect=OSError),
        patch("shutil.get_terminal_size", return_value=GRID),
    ):
        stdout.fileno.return_value = 1
        assert viewer._grid() == GRID


def test_pixels_prefers_measured_size_then_uses_cell_geometry():
    with (
        patch.object(viewer, "_terminal_pixels", side_effect=[(901, 501), (0, 0)]),
        patch.object(viewer, "_grid", return_value=GRID),
        patch(
            "textual_image._terminal.get_cell_size",
            return_value=SimpleNamespace(width=10, height=20),
        ) as cells,
    ):
        assert viewer._pixels() == (901, 501)
        cells.assert_not_called()
        assert viewer._pixels() == (800, 480)


@pytest.mark.parametrize("kind", ["rex", "herdr", "iterm2"])
def test_draw_selects_host_protocol(kind, small_png):
    with (
        patch.object(viewer, "_print_kitty_png") as kitty,
        patch.object(viewer, "_print_iterm2_png") as iterm,
        patch.object(viewer.sys, "stdout") as stdout,
    ):
        viewer._draw(kind, small_png, GRID)
        selected, other = (iterm, kitty) if kind == "iterm2" else (kitty, iterm)
        selected.assert_called_once_with(small_png, grid=GRID)
        other.assert_not_called()
        stdout.flush.assert_called_once()


def test_failed_resize_keeps_original_png_without_stretching(small_png):
    chart = Mock(spec=PaneChart)
    chart.render.side_effect = ValueError("invalid size")
    with (
        patch.object(viewer, "_pixels", return_value=(800, 480)),
        patch.object(viewer, "_draw") as draw,
    ):
        assert viewer._present("rex", small_png, chart, GRID) == small_png
    chart.render.assert_called_once_with(800, 480)
    draw.assert_called_once_with("rex", small_png, None)


def client(request):
    connection = MagicMock()
    connection.makefile.return_value = BytesIO(request)
    return connection


def test_viewer_recovers_from_bad_request_and_coalesces_resizes(small_png):
    chart = PaneChart({}, "7d", {})
    bad = client(b"chart:invalid\n" + small_png)
    size = client(b"size")
    frame = client(b"chart:" + chart.encode() + b"\n" + small_png)
    listener = MagicMock()
    listener.accept.side_effect = [
        (bad, None),
        (size, None),
        (frame, None),
        TimeoutError,
        TimeoutError,
        TimeoutError,
        KeyboardInterrupt,
    ]
    final = os.terminal_size((100, 30))
    with (
        patch.object(viewer, "socket") as sockets,
        patch.object(viewer, "_terminal_pixels", return_value=(800, 480)),
        patch.object(
            viewer,
            "_grid",
            side_effect=[GRID, GRID, os.terminal_size((90, 25)), final, final],
        ),
        patch.object(viewer, "_present", return_value=small_png) as present,
        pytest.raises(KeyboardInterrupt),
    ):
        sockets.socket.return_value.__enter__.return_value = listener
        viewer.serve("rex", "unused")

    bad.sendall.assert_not_called()
    size.sendall.assert_called_once_with(b"800 480")
    frame.sendall.assert_called_once_with(b"1")
    assert present.call_args_list == [
        call("rex", small_png, chart, GRID),
        call("rex", small_png, chart, final),
    ]
