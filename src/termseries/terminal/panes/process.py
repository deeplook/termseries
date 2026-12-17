"""Small, bounded local queries for identifying a terminal pane's caller."""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any


def run(command: list[str]) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Timed out calling {command[0]}.") from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{command[0]} failed.")
    return result.stdout


def query(command: list[str]) -> dict[str, Any]:
    try:
        result = json.loads(run(command))
    except ValueError as exc:
        raise RuntimeError("Invalid pane response.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Invalid pane response.")
    return result


def lineage() -> list[int]:
    """Account for shells, uv and agent subprocesses, even with captured I/O."""
    parents = {}
    for row in run(["ps", "-ax", "-o", "pid=,ppid="]).splitlines():
        fields = row.split()
        if len(fields) == 2 and all(value.isdecimal() for value in fields):
            parents[int(fields[0])] = int(fields[1])
    pid = os.getpid()
    result = []
    while pid > 1 and pid not in result:
        result.append(pid)
        pid = parents.get(pid, 0)
    return result
