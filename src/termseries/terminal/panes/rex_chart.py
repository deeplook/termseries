"""Manage floating Rex charts for a verified originating block."""

from __future__ import annotations

import json
import re
import sys
from contextlib import ExitStack, suppress
from pathlib import Path
from uuid import uuid4

from termseries.terminal.panes import rex
from termseries.terminal.panes import session as panes
from termseries.terminal.panes.process import query, run

SCRIPT = Path(__file__).with_name("layer.lua").resolve()


def command(origin: str) -> list[str]:
    return [
        rex.executable(),
        "do",
        "--autostart=false",
        "-s",
        origin,
        "-b",
        origin,
        str(SCRIPT),
        "--json",
    ]


class Layer:
    """Keep measurement and delivery together, even across concurrent requests."""

    def __init__(self, resources: ExitStack, *, new: bool = False) -> None:
        self.new = new
        self.resources = resources
        self.origin: str | None = None
        self.created: str | None = None

    def rollback(self) -> None:
        if self.created and self.origin:
            args = {
                "operation": "rollback",
                "origin": self.origin,
                "token": self.created,
            }
            with suppress(OSError, RuntimeError):
                run([*command(self.origin), "--args", json.dumps(args)])

    def __call__(self, kind: str, origin: str, payload: bytes) -> bytes:
        import fcntl

        if kind != "rex" or not re.fullmatch(r"block:[0-9a-fA-F-]+", origin):
            raise RuntimeError("The floating chart requires a Rex block.")
        directory = Path.home() / ".cache" / "termseries" / "rex"
        state = directory / f"{origin}.json"
        if self.origin is None:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            lock = self.resources.enter_context(state.with_suffix(".lock").open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.origin = origin
            self.resources.callback(self.rollback)
        elif self.origin != origin:
            raise RuntimeError("Rex origin changed during rendering.")

        sockets = panes._directory()
        token = uuid4().hex
        viewer = [
            sys.executable,
            "-I",
            "-m",
            "termseries.terminal.panes.viewer",
            "rex",
            str(sockets / token),
        ]
        args = {
            "operation": "present",
            "new": self.new,
            "origin": origin,
            "viewer": viewer,
            "token": token,
        }
        record = query([*command(origin), "--args", json.dumps(args)])
        key = record.get("token")
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
            raise RuntimeError("Invalid Rex chart record.")
        self.new = False
        if key == token or record.get("recovered"):
            pending = state.with_suffix(".tmp")
            self.resources.callback(pending.unlink, missing_ok=True)
            pending.write_text(json.dumps(record), encoding="utf-8")
            pending.replace(state)
        if key == token:
            self.created = token
            reply = panes._wait_for_viewer(sockets / token, payload, kind)
        else:
            received = panes._send(sockets / key, payload)
            if received is None:
                raise RuntimeError(
                    "Chart viewer stopped. Close the floating layer and retry."
                )
            reply = received
        if payload != b"size" and reply == b"1":
            self.created = None
        return reply


def origin(host: str) -> str:
    kind, block = panes._origin(host)
    if kind != "rex":
        raise RuntimeError(f"Floating charts require Rex. Detected {kind}.")
    return block


def toggle(host: str) -> str:
    block = origin(host)
    options = {"operation": "toggle", "origin": block}
    return str(json.loads(run([*command(block), "--args", json.dumps(options)])))
