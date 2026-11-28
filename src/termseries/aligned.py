"""Event-relative elapsed-time coordinates shared by both renderers."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from termseries.types import TimeSeries


def align_series(
    data: dict[str, TimeSeries],
    events: dict[str, datetime] | None = None,
    values: str = "indexed",
) -> dict[str, tuple[list[float], list[float]]]:
    """Align in elapsed UTC days; omitted events use first finite observations.

    Explicit mappings must cover all series. Indexing uses the first finite
    observation at or after the event, retaining negative elapsed coordinates.
    """
    if values not in ("raw", "indexed"):
        raise ValueError("Aligned values must be raw or indexed.")
    if events and events.keys() != data.keys():
        raise ValueError("--align must specify exactly every series name.")
    result = {}
    for name, points in data.items():
        ordered = sorted(points)
        finite = [(dt, v) for dt, v in ordered if math.isfinite(v)]
        if not finite:
            raise ValueError(f"No finite observations for {name}.")
        event = events[name] if events else finite[0][0]
        if event.tzinfo is None:
            raise ValueError("Alignment timestamps must include a timezone.")
        baseline = 1.0
        if values == "indexed":
            candidates = [v for dt, v in finite if dt >= event]
            if not candidates or candidates[0] == 0:
                raise ValueError(
                    f"No nonzero indexing baseline at or after event for {name}."
                )
            baseline = candidates[0]
        result[name] = (
            [
                (
                    dt.astimezone(timezone.utc) - event.astimezone(timezone.utc)
                ).total_seconds()
                / 86400
                for dt, _ in ordered
            ],
            [v / baseline * 100 if values == "indexed" else v for _, v in ordered],
        )
    if not result:
        raise ValueError("No data series provided.")
    return result
