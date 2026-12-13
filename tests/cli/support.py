"""Shared CLI runner, output normalization and source fixtures."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from typer.testing import CliRunner

runner = CliRunner()

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _plain(output: str) -> str:
    """Strip ANSI color codes Rich adds when it detects a color-capable terminal.

    Typer's error rendering styles individual `--flag` tokens with their own
    color runs, splitting substrings like '--last' across escape sequences;
    whether that happens depends on the environment (e.g. GitHub Actions
    forces color even for captured, non-tty output), so assertions against
    raw result.output are flaky across environments.
    """
    return _ANSI_RE.sub("", output)


_FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 25  # minimal non-empty bytes
_FAKE_DATA = {"FAKE": [(datetime(2024, 1, 1, tzinfo=timezone.utc), 100.0)]}
