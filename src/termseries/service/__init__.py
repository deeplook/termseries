"""Fetch, plot and compare stored series, for the MCP server and Python callers.

The functions return dataclasses and raise ``ValueError``, ``RuntimeError`` or
``OSError``. They never print: the MCP server speaks its protocol on stdout.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def plain_errors() -> Iterator[None]:
    """Report the errors of reused command line checks as ``ValueError``."""
    import typer

    try:
        yield
    except typer.BadParameter as exc:
        raise ValueError(exc.message) from exc
