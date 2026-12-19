"""Bounded, session-local observation reuse; explicit refresh always fetches."""

from collections.abc import Callable
from datetime import datetime, timezone

from termseries.timeseries.periods import filter_period, parse_period
from termseries.types import TimeSeries


class ObservationCache:
    def __init__(
        self,
        fetch: Callable[[list[str], str], dict[str, TimeSeries]],
        resolution: Callable[[str], str] | None = None,
    ) -> None:
        self.fetch = fetch
        self.resolution = resolution
        # When the data returned by the last load() was fetched.
        self.fetched_at: datetime | None = None
        self.records: list[
            tuple[tuple[str, ...], str, dict[str, TimeSeries], datetime]
        ] = []

    def load(
        self, inputs: list[str], period: str, *, refresh: bool = False
    ) -> dict[str, TimeSeries]:
        inputs = list(dict.fromkeys(inputs))
        found: dict[str, TimeSeries] = {}
        reused_at: list[datetime] = []
        if not refresh:
            for names, old_period, data, fetched_at in reversed(self.records):
                narrower = False
                if old_period != period:
                    # Calendar-relative and max/auto requests are only reused exactly.
                    if not self.resolution or period in {"max", "auto"}:
                        continue
                    if old_period in {"max", "auto"}:
                        continue
                    # A window with an exact start may hold less than its length.
                    if "@" in old_period:
                        continue
                    if not (period[0].isdigit() and old_period[0].isdigit()):
                        continue
                    old_span, span = parse_period(old_period), parse_period(period)
                    if (
                        old_span is None
                        or span is None
                        or old_span < span
                        or self.resolution(old_period) != self.resolution(period)
                    ):
                        continue
                    narrower = True
                if names == tuple(inputs) or (set(names) == set(inputs) == set(data)):
                    self.fetched_at = fetched_at
                    result = {name: list(points) for name, points in data.items()}
                    if set(data) == set(inputs):
                        result = {name: result[name] for name in inputs}
                    return (
                        self._filter(result, period, fetched_at) if narrower else result
                    )
                # Split only sources whose input names map one-to-one to series.
                if set(names) != set(data):
                    continue
                for name in inputs:
                    if name in data and name not in found:
                        reused_at.append(fetched_at)
                        found[name] = (
                            filter_period(data[name], period, reference=fetched_at)
                            if narrower
                            else list(data[name])
                        )
        missing = [name for name in inputs if name not in found]
        if not missing:
            self.fetched_at = min(reused_at)
            return {name: found[name] for name in inputs}
        fetched_at = datetime.now(timezone.utc)
        fetched = self.fetch(missing, period)
        if not fetched or not any(fetched.values()):
            raise RuntimeError("No observations returned for these source inputs.")
        if refresh:
            self.store(inputs, period, fetched, fetched_at)
            if set(fetched) == set(inputs):
                fetched = {name: fetched[name] for name in inputs}
            return {name: list(points) for name, points in fetched.items()}
        result = {**found, **fetched}
        # Keep the whole applied set so eviction cannot discard part of a redraw.
        retained = {name: list(points) for name, points in result.items()}
        self.fetched_at = min([fetched_at, *reused_at])
        self.records.append((tuple(inputs), period, retained, self.fetched_at))
        self.records = self.records[-8:]
        if set(result) == set(inputs):
            result = {name: result[name] for name in inputs}
        return {name: list(points) for name, points in result.items()}

    def store(
        self,
        inputs: list[str],
        period: str,
        data: dict[str, TimeSeries],
        fetched_at: datetime,
    ) -> None:
        """Replace everything held with one complete refresh fetched elsewhere."""
        # Never publish a partial refresh after a failed fetch.
        if not data or not any(data.values()):
            raise RuntimeError("No observations returned for these source inputs.")
        retained = {name: list(points) for name, points in data.items()}
        self.records = [
            (tuple(dict.fromkeys(inputs)), period, retained, fetched_at),
        ]
        self.fetched_at = fetched_at

    @staticmethod
    def _filter(
        data: dict[str, TimeSeries], period: str, reference: datetime
    ) -> dict[str, TimeSeries]:
        return {
            name: filter_period(points, period, reference=reference)
            for name, points in data.items()
        }
