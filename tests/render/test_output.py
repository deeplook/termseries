"""PNG file names and terminal output dispatch."""

from unittest.mock import patch

import pytest

from termseries.output import auto_output_filename as _auto_output_filename
from termseries.render.output import _output_png


@pytest.mark.usefixtures("_clean_env")
class TestOutputPng:
    def test_kitty_dispatch(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("TERM", "xterm-kitty")
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_kitty_png") as mock,
        ):
            _output_png(small_png, ["A"], (4, 1), "7d")
        mock.assert_called_once_with(small_png)

    def test_iterm2_dispatch(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "iTerm.app")
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_iterm2_png") as mock,
        ):
            _output_png(small_png, ["A"], (4, 1), "7d")
        mock.assert_called_once_with(small_png)

    def test_sixel_dispatch(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "WezTerm")
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_sixel_png") as mock,
        ):
            _output_png(small_png, ["A"], (4, 1), "7d")
        mock.assert_called_once_with(small_png)

    def test_explicit_sixel_protocol_bypasses_auto_detection(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """--output inline --protocol sixel is the escape hatch for terminals
        (e.g. a Sixel-patched xterm build) that auto-detection can't
        recognize -- unlike output="auto", output="inline" always honors an
        explicit protocol without gating on auto-detection first."""
        monkeypatch.setenv("TERM", "xterm")  # auto-detection alone says False
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_sixel_png") as mock,
        ):
            _output_png(
                small_png, ["A"], (4, 1), "7d", output="inline", protocol="sixel"
            )
        mock.assert_called_once_with(small_png)

    def test_fallback_writes_file(
        self,
        small_png: bytes,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pytest.TempPathFactory,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _output_png(small_png, ["AAPL", "MSFT"], (16, 9), "1mo")
        written = tmp_path / "termseries_AAPL-MSFT_1mo_16x9.png"
        assert written.exists()
        assert written.read_bytes() == small_png

    def test_named_output_bad_path_raises_runtime_error(self, small_png: bytes) -> None:
        """A named output path whose parent directory doesn't exist must
        raise a clean RuntimeError, not a raw FileNotFoundError."""
        with pytest.raises(RuntimeError, match="Could not write to"):
            _output_png(small_png, ["A"], (4, 1), "7d", output="/no/such/dir/out.png")

    def test_cascade_kitty_before_iterm2(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When both Kitty and iTerm2 env vars are set, Kitty wins."""
        monkeypatch.setenv("TERM", "xterm-kitty")
        monkeypatch.setenv("TERM_PROGRAM", "iTerm.app")
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_kitty_png") as kitty_mock,
            patch("termseries.render.output._print_iterm2_png") as iterm_mock,
        ):
            _output_png(small_png, ["A"], (4, 1), "7d")
        kitty_mock.assert_called_once()
        iterm_mock.assert_not_called()

    def test_cascade_iterm2_before_sixel(
        self, small_png: bytes, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When both iTerm2 and Sixel env vars are set, iTerm2 wins."""
        monkeypatch.setenv("TERM_PROGRAM", "iTerm.app")
        monkeypatch.setenv("TERM", "foot")
        with (
            patch("sys.stdout.isatty", return_value=True),
            patch("termseries.render.output._print_iterm2_png") as iterm_mock,
            patch("termseries.render.output._print_sixel_png") as sixel_mock,
        ):
            _output_png(small_png, ["A"], (4, 1), "7d")
        iterm_mock.assert_called_once()
        sixel_mock.assert_not_called()

    def test_many_tickers_filename(
        self,
        small_png: bytes,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pytest.TempPathFactory,
    ) -> None:
        """Filenames with >6 tickers get truncated with a 'plus' suffix."""
        monkeypatch.chdir(tmp_path)
        tickers = ["A", "B", "C", "D", "E", "F", "G", "H"]
        _output_png(small_png, tickers, (4, 1), "7d")
        written = tmp_path / "termseries_A-B-C-D-E-F-plus2_7d_4x1.png"
        assert written.exists()

    def test_long_series_names_filename_is_shortened(
        self,
        small_png: bytes,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pytest.TempPathFactory,
    ) -> None:
        """Very long series names are shortened to avoid OS filename limits."""
        monkeypatch.chdir(tmp_path)
        names = [
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-ALPHA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-BETA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-GAMMA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-DELTA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-EPSILON-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-ZETA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
            "VERY-LONG-GENERIC-PREDICTION-MARKET-LABEL-FOR-CANDIDATE-ETA-WITH-EXTRA-DESCRIPTIVE-TEXT:YES",
        ]
        _output_png(small_png, names, (4, 1), "30d")
        written = next(tmp_path.glob("termseries_*_30d_4x1.png"))
        assert written.exists()
        assert len(written.name) < 180


class TestAutoOutputFilename:
    def test_reserved_characters_are_sanitized(self) -> None:
        """Characters invalid in Windows filenames (e.g. ':') are replaced."""
        name = _auto_output_filename(["MARKET-LABEL:YES"], "30d", (4, 1))
        assert not set('<>:"/\\|?*').intersection(name)


@pytest.mark.usefixtures("_clean_env")
@pytest.mark.parametrize("protocol", ["kitty", "iterm2", "sixel"])
def test_unknown_terminal_uses_probe(small_png: bytes, protocol: str) -> None:
    replies = {name: name == protocol for name in ("kitty", "iterm2", "sixel")}
    with (
        patch("sys.stdout.isatty", return_value=True),
        patch(
            "termseries.render.output.detect_supported_image_protocols",
            return_value=replies,
        ),
        patch(f"termseries.render.output._print_{protocol}_png") as emit,
    ):
        _output_png(small_png, ["A"], (4, 1), "7d")
    emit.assert_called_once_with(small_png)


@pytest.mark.usefixtures("_clean_env")
@pytest.mark.parametrize(
    ("key", "value"), [("TERM_PROGRAM", "ghostty"), ("KITTY_WINDOW_ID", "7")]
)
def test_known_terminal_skips_probe(
    small_png: bytes, monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    monkeypatch.setenv(key, value)
    with (
        patch("sys.stdout.isatty", return_value=True),
        patch(
            "termseries.render.output.detect_supported_image_protocols",
            side_effect=AssertionError,
        ),
        patch("termseries.render.output._print_kitty_png") as emit,
    ):
        _output_png(small_png, ["A"], (4, 1), "7d")
    emit.assert_called_once_with(small_png)


def test_auto_filename_preserves_stem_across_formats():
    names = ["long:name" * 20]
    png = _auto_output_filename(names, "7d", (4, 1))
    html = _auto_output_filename(names, "7d", (4, 1), extension="html")
    assert png.endswith(".png")
    assert html == png.removesuffix(".png") + ".html"


@pytest.mark.parametrize(
    ("docker", "ssh", "message"),
    [
        (True, True, "Docker container"),
        (False, True, "remote machine"),
        (False, False, None),
    ],
)
def test_clipboard_location_warning(docker, ssh, message, small_png, tmp_path, capsys):
    with (
        patch("termseries.render.output._copy_to_clipboard") as copy,
        patch("termseries.render.output._is_docker", return_value=docker),
        patch("termseries.render.output._is_ssh_session", return_value=ssh),
    ):
        _output_png(
            small_png, ["A"], (4, 1), "7d", copy=True, output=str(tmp_path / "a.png")
        )
    copy.assert_called_once_with(small_png)
    out = capsys.readouterr().out
    assert "copied to clipboard" in out
    if message:
        assert message in out
    else:
        assert "may not reach" not in out
