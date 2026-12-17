"""Resolve saved chart preferences and record their origins for inspection."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TypeVar

import typer
from dotenv import dotenv_values

from termseries.cli.validation import _parse_ratio

T = TypeVar("T")


def _config_path() -> Path | None:
    """Prefer the working directory over the user configuration."""
    candidates = (
        Path.cwd() / ".termseries.env",
        Path.home() / ".config" / "termseries" / "termseries.env",
    )
    return next((path for path in candidates if path.is_file()), None)


def _load_config(path: Path | None = None) -> dict[str, str]:
    path = path or _config_path()
    if path is None:
        return {}
    raw = dotenv_values(path)
    return {k.lower(): v for k, v in raw.items() if v is not None}


def parse_bool(value: str) -> bool:
    if value.lower() in {"yes", "true", "on", "1"}:
        return True
    if value.lower() in {"no", "false", "off", "0"}:
        return False
    raise ValueError("expected true or false")


def parse_ratio(value: str) -> str:
    if value.strip().lower() not in ("fit", "fill"):
        _parse_ratio(value)
    return value


@dataclass(frozen=True, slots=True)
class PreferenceReport:
    source: str
    rows: tuple[tuple[str, str, str], ...]
    flags: tuple[str, ...]


class Preferences:
    """Apply file settings only to parameters left at their CLI defaults."""

    def __init__(self, ctx: typer.Context, path: Path | None, disabled: bool):
        if disabled and path is not None:
            raise typer.BadParameter("--config and --no-config cannot be combined.")
        self.ctx = ctx
        # The demo launches fresh CLI processes. Preserve explicit choices only.
        self.flags: list[str] = []
        if disabled:
            self.flags.append("--no-config")
        elif path is not None:
            self.flags.extend(("--config", str(path)))
        self.rows: list[tuple[str, str, str]] = []
        self.saved: dict[str, str] = {}
        self.source = "disabled" if disabled else "none found"
        if disabled:
            return
        path = path or _config_path()
        if path is None:
            return
        if not path.is_file():
            raise typer.BadParameter(f"--config requires an existing file: {path}")
        try:
            self.saved = _load_config(path)
        except (OSError, UnicodeError) as exc:
            raise typer.BadParameter(f"Cannot read {path}: {exc}") from exc
        self.source = str(path)

    def resolve(self, key: str, value: T, parse: Callable[[str], T | None]) -> T:
        source = self.ctx.get_parameter_source(key)
        origin = "default"
        if source is not None and source.name != "DEFAULT":
            origin = "CLI"
        elif key in self.saved:
            raw = self.saved[key]
            try:
                if not raw:
                    raise ValueError("empty preference")
                parsed = parse(raw)
                if parsed is None:
                    raise ValueError("missing preference")
                value = parsed
                origin = "file"
            except (ValueError, typer.BadParameter):
                typer.echo(
                    f"Warning: invalid {key} {raw!r} in {self.source}, using default",
                    err=True,
                )
        display = value.value if isinstance(value, Enum) else str(value)
        if isinstance(value, bool):
            display = display.lower()
        if origin == "CLI":
            if isinstance(value, bool):
                negative = "--reuse-pane" if key == "new_pane" else "--no-legend"
                self.flags.append("--" + key.replace("_", "-") if value else negative)
            else:
                self.flags.extend(("--" + key.replace("_", "-"), display))
        self.rows.append((key.upper(), display, origin))
        return value

    def report(
        self, ratio: tuple[int, int] | None, pixels: tuple[int, int] | None, fill: bool
    ) -> PreferenceReport:
        rows = []
        for key, value, origin in self.rows:
            if key == "RATIO":
                if pixels and origin == "default":
                    ratio = pixels
                    origin = "CLI dimensions"
                value = (
                    f"{ratio[0]}:{ratio[1]}" if ratio else ("fill" if fill else "fit")
                )
            rows.append((key, value, origin))
        return PreferenceReport(self.source, tuple(rows), tuple(self.flags))
