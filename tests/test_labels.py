"""Shared-prefix removal from series labels."""

from __future__ import annotations

import pytest

from termseries.chart.labels import strip_common_prefix


@pytest.mark.parametrize(
    ("names", "labels", "prefix"),
    [
        (["d.price", "d.volume"], ["price", "volume"], "d."),
        (
            ["sensor.living_temp", "sensor.living_hum"],
            ["temp", "hum"],
            "sensor.living_",
        ),
        (["AAPL", "AMZN"], ["AAPL", "AMZN"], ""),  # no separator: never mid-word
        (["sensor.a", "other.b"], ["sensor.a", "other.b"], ""),
        (["x.a", "x.a.b"], ["a", "a.b"], "x."),
        (["only.one"], ["only.one"], ""),
        (["x.", "x.y"], ["x.", "x.y"], ""),  # would leave an empty label
        (["Tesla Inc", "Tesla Motors"], ["Inc", "Motors"], "Tesla "),
        # Bare numbers say nothing, so the cut moves to an earlier separator.
        (["sensor.room_1", "sensor.room_2"], ["room_1", "room_2"], "sensor."),
        (["temp_1", "temp_2"], ["temp_1", "temp_2"], ""),
    ],
)
def test_strip_common_prefix(names: list[str], labels: list[str], prefix: str) -> None:
    result, removed = strip_common_prefix(names)
    assert [result[name] for name in names] == labels
    assert removed == prefix
