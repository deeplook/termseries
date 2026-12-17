"""A fitted chart's in-memory render inputs, independent of the source CLI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from termseries.timeseries.trading import TradingClock
from termseries.types import TimeSeries


def _encode_value(value: object) -> object:
    if isinstance(value, TradingClock):
        return {"sessions": value.sessions, "bounds": (value.start, value.end)}
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot send {type(value).__name__} to a chart pane.")


def _interval(pair: list[str]) -> tuple[datetime, datetime]:
    return datetime.fromisoformat(pair[0]), datetime.fromisoformat(pair[1])


@dataclass
class PaneChart:
    series: dict[str, TimeSeries]
    period: str
    options: dict[str, Any]
    style: Path | None = None

    def encode(self) -> bytes:
        """Only send plotted data and figure settings, never source credentials."""
        return json.dumps(
            [
                self.series,
                self.period,
                self.options,
                str(self.style.resolve()) if self.style else None,
            ],
            default=_encode_value,
            separators=(",", ":"),
        ).encode()

    @classmethod
    def decode(cls, payload: bytes) -> PaneChart:
        series, period, options, style = json.loads(payload)
        data = {
            label: [(datetime.fromisoformat(t), value) for t, value in points]
            for label, points in series.items()
        }
        if options.get("xlim"):
            options["xlim"] = tuple(map(datetime.fromisoformat, options["xlim"]))
        if options.get("align"):
            options["align"] = {
                name: datetime.fromisoformat(t) for name, t in options["align"].items()
            }
        if options.get("trading_clock"):
            clock = options["trading_clock"]
            options["trading_clock"] = TradingClock(
                [_interval(pair) for pair in clock["sessions"]],
                *_interval(clock["bounds"]),
            )
        return cls(data, period, options, Path(style) if style else None)

    def render(self, width: int, height: int) -> bytes:
        from matplotlib import rc_context

        from termseries.render.figure import _render_png, figure_inches

        if min(width, height) <= 0 or width * height > 100_000_000:
            raise ValueError("Invalid pane dimensions.")
        # A long-lived viewer can receive charts with different custom styles.
        with rc_context():
            return _render_png(
                self.series,
                (width, height),
                self.period,
                figsize=figure_inches(width, height),
                save_dpi=100,
                style_override=self.style,
                **self.options,
            )
