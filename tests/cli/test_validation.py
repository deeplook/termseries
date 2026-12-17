"""Tests for the CLI value parsers."""

import pytest
import typer

from termseries.cli.validation import _parse_ratio

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TestParseRatio:
    def test_basic(self) -> None:
        assert _parse_ratio("4:1") == (4, 1)

    def test_larger(self) -> None:
        assert _parse_ratio("16:10") == (16, 10)

    def test_whitespace(self) -> None:
        assert _parse_ratio("  4 : 1  ") == (4, 1)

    def test_not_enough_parts(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("4")

    def test_too_many_parts(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("4:1:2")

    def test_empty_parts(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio(":")

    def test_non_integer(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("4.5:1")

    def test_zero_width(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("0:1")

    def test_negative(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("-1:5")

    def test_letters(self) -> None:
        with pytest.raises(typer.BadParameter):
            _parse_ratio("a:b")

    def test_extreme_ratio_rejected(self) -> None:
        """A degenerate ratio (e.g. a typo'd extra digit) must be rejected
        before it can crash matplotlib/Pillow with a near-zero-size figure."""
        with pytest.raises(typer.BadParameter, match="too extreme"):
            _parse_ratio("99999:1")

    def test_ratio_at_the_boundary_is_accepted(self) -> None:
        assert _parse_ratio("100:1") == (100, 1)
        assert _parse_ratio("1:100") == (1, 100)

    def test_ratio_just_over_the_boundary_rejected(self) -> None:
        with pytest.raises(typer.BadParameter, match="too extreme"):
            _parse_ratio("101:1")
