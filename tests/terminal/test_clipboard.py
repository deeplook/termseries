"""Clipboard commands are mocked, but temporary PNGs are real."""

import subprocess
from unittest.mock import patch

import pytest

from termseries.terminal.clipboard import _copy_to_clipboard


@pytest.mark.parametrize(
    ("platform", "command"), [("darwin", "osascript"), ("win32", "powershell")]
)
@pytest.mark.parametrize("fails", [False, True])
def test_clipboard_temp_file(
    platform, command, fails, small_png, tmp_path, monkeypatch
):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    def copy(args, *, check, **kwargs):
        assert args[0] == command and check
        (image,) = tmp_path.glob("*.png")
        assert str(image) in args[-1]
        assert image.read_bytes() == small_png
        if fails:
            raise subprocess.CalledProcessError(1, args)

    with (
        patch("sys.platform", platform),
        patch("subprocess.run", side_effect=copy) as run,
    ):
        if fails:
            with pytest.raises(subprocess.CalledProcessError):
                _copy_to_clipboard(small_png)
        else:
            _copy_to_clipboard(small_png)
        run.assert_called_once()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("display", "command"),
    [
        ("wayland-0", ["wl-copy", "--type", "image/png"]),
        ("", ["xclip", "-selection", "clipboard", "-t", "image/png"]),
    ],
)
def test_linux_clipboard(display, command, small_png, monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", display)
    with patch("sys.platform", "linux"), patch("subprocess.run") as run:
        _copy_to_clipboard(small_png)
    run.assert_called_once_with(command, input=small_png, check=True)
