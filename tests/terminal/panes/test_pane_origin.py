"""Verify caller identity before delivering charts or opening new splits."""

import os
import shlex
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.cli import app
from termseries.terminal.panes import herdr, rex
from termseries.terminal.panes import process as pane_process
from termseries.terminal.panes import session as panes
from tests.cli.support import runner


@pytest.fixture
def local(monkeypatch):
    if os.name != "posix":
        pytest.skip("Local terminal panes need POSIX")
    for name in ("SSH_CONNECTION", "SSH_CLIENT", "REX_BLOCK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HERDR_PANE_ID", "w1:p2")
    monkeypatch.setenv("ITERM_SESSION_ID", "w0p0:stale")
    monkeypatch.setattr(panes, "lineage", lambda: [305, 304, 303, 302])


def test_lineage_ignores_init_and_other_branches(monkeypatch):
    monkeypatch.setattr(pane_process.os, "getpid", lambda: 305)
    with patch.object(
        pane_process, "run", return_value="305 304\n 301 1\n304 303\n303 1\n"
    ):
        assert pane_process.lineage() == [305, 304, 303]


@pytest.mark.parametrize("host", ["auto", "herdr"])
def test_stale_id_blocks_delivery_and_iterm_fallback(local, host, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    with (
        patch.object(herdr, "processes", return_value={1234}),
        patch.object(panes, "_request") as request,
        pytest.raises(RuntimeError, match="Cannot verify"),
    ):
        panes.display(b"chart", panes.PaneOptions(host))
    request.assert_not_called()


def test_nearest_verified_ancestor_wins(local, monkeypatch):
    monkeypatch.setenv("REX_BLOCK", "block:123")
    with (
        patch.object(herdr, "processes", return_value={304}) as ids,
        patch.object(rex, "processes", return_value={303}),
    ):
        assert panes._origin("auto") == ("herdr", "w1:p2")
        assert panes._origin("rex") == ("rex", "block:123")
        ids.return_value = {303}
        with pytest.raises(RuntimeError, match="Cannot verify"):
            panes._origin("auto")
        ids.return_value = {999}
        assert panes._origin("auto") == ("rex", "block:123")
        with pytest.raises(RuntimeError, match="Cannot verify"):
            panes._origin("herdr")


def test_host_process_reports(local):
    info = {
        "pane_id": "w1:p2",
        "shell_pid": 303,
        "foreground_processes": [{"pid": 304}],
    }
    with patch.object(herdr, "query", return_value={"result": {"process_info": info}}):
        assert panes._origin("auto") == ("herdr", "w1:p2")
        assert herdr.processes("other") == set()
    with patch.object(
        rex, "query", return_value={"child": {"pid": 303}, "foreground": {"pid": 304}}
    ):
        assert rex.processes("block:123") == {303, 304}


@pytest.mark.parametrize(
    ("split", "direction"), [("below", "down"), ("right", "right")]
)
def test_herdr_splits_and_runs_only_in_created_pane(split, direction):
    with (
        patch.object(
            herdr, "query", return_value={"result": {"pane": {"pane_id": "w1:p3"}}}
        ) as query,
        patch.object(herdr, "run") as run,
    ):
        panes._launch(
            "herdr", "w1:p2", Path("a socket"), panes.PaneOptions("herdr", split, 35)
        )
    query.assert_called_once_with(
        [
            "herdr",
            "pane",
            "split",
            "--pane",
            "w1:p2",
            "--direction",
            direction,
            "--ratio",
            "0.65",
            "--no-focus",
        ]
    )
    command = run.call_args.args[0]
    assert command[:4] == ["herdr", "pane", "run", "w1:p3"]
    assert shlex.split(command[4]) == [
        "exec",
        sys.executable,
        "-I",
        "-m",
        "termseries.terminal.panes.viewer",
        "herdr",
        "a socket",
    ]


@pytest.mark.parametrize("reply", [{}, {"result": {"pane": {"pane_id": "w1:p2"}}}])
def test_no_shell_input_without_new_pane(reply):
    with (
        patch.object(herdr, "query", return_value=reply),
        patch.object(herdr, "run") as run,
    ):
        with pytest.raises(RuntimeError):
            herdr.launch("w1:p2", ["python"], "below", 50)
        run.assert_not_called()


def test_herdr_unsupported_direction():
    with (
        patch.object(herdr, "query") as query,
        pytest.raises(RuntimeError, match="below or right"),
    ):
        herdr.launch("w1:p2", ["python"], "above", 50)
    query.assert_not_called()


def test_herdr_dry_run(local):
    with patch.object(herdr, "processes") as processes:
        result = runner.invoke(
            app,
            [
                "--no-config",
                "--dry-run",
                "--output",
                "pane",
                "--pane",
                "herdr",
                "yahoo",
                "TSLA",
            ],
        )
    assert result.exit_code == 0, result.output
    processes.assert_not_called()


def test_unavailable_host_does_not_hide_verified_origin(local, monkeypatch):
    monkeypatch.setenv("REX_BLOCK", "block:123")
    with (
        patch.object(rex, "processes", side_effect=RuntimeError("gone")),
        patch.object(herdr, "processes", return_value={304}),
    ):
        assert panes._origin("auto") == ("herdr", "w1:p2")
        with pytest.raises(RuntimeError, match="gone"):
            panes._origin("rex")
