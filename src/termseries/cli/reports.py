"""Versioned JSON reports for CLI consumers."""

from __future__ import annotations

import json
from importlib.metadata import version
from importlib.util import find_spec

import typer

from termseries.cli.validation import _VALID_PROTOCOLS
from termseries.terminal.panes import browser
from termseries.types import Backend, Mode

SOURCES = ("yahoo", "polymarket", "csv", "hass", "obsidian")


def emit_json(**fields: object) -> None:
    typer.echo(json.dumps({"schema_version": 1, **fields}, allow_nan=False))


def capabilities_report() -> dict[str, object]:
    return {
        "version": version("termseries"),
        "sources": SOURCES,
        "modes": [mode.value for mode in Mode],
        "backends": {
            Backend.matplotlib.value: {"available": True, "format": "png"},
            Backend.plotly.value: {
                "available": find_spec("plotly") is not None,
                "format": "html",
            },
        },
        "floating_panes": ["rex"],
        "html_panes": {browser.COMMAND: {"available": browser.available()}},
        "panes": ["rex", "herdr", "iterm2"],
        "protocols": sorted(_VALID_PROTOCOLS - {"auto"}),
    }
