"""Process discovery and host response validation."""

import subprocess
from unittest.mock import patch

import pytest

from termseries.terminal.panes import process


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (subprocess.TimeoutExpired("rex", 5), "Timed out calling rex"),
        (subprocess.CompletedProcess([], 1, stderr="  pane gone\n"), "pane gone"),
        (subprocess.CompletedProcess([], 1, stderr=""), "rex failed"),
        (subprocess.CompletedProcess([], 0, stdout="error"), "Invalid pane response"),
        (subprocess.CompletedProcess([], 0, stdout="[]"), "Invalid pane response"),
    ],
)
def test_host_errors(reply, error):
    with (
        patch("subprocess.run", side_effect=[reply]),
        pytest.raises(RuntimeError, match=error),
    ):
        process.query(["rex", "list"])


def test_host_object():
    reply = subprocess.CompletedProcess([], 0, stdout='{"panes": []}')
    with patch("subprocess.run", return_value=reply):
        assert process.query(["rex", "list"]) == {"panes": []}


def test_lineage_ignores_invalid_rows_and_stops_at_cycle():
    with (
        patch.object(process, "run", return_value="10 9\n9 10\n10 invalid\n10 8 7\n"),
        patch("os.getpid", return_value=10),
    ):
        assert process.lineage() == [10, 9]
