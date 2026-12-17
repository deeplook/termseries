"""Keep the data snapshots a live browser viewer works from."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from threading import Lock
from uuid import uuid4

from termseries.timeseries.cache import ObservationCache
from termseries.types import TimeSeries


class ViewerSnapshots:
    """Keep up to eight live viewer snapshots, keyed by token and source inputs."""

    def __init__(
        self,
        observation_cache: ObservationCache,
        period: str,
        unit_resolver: Callable[[str], str] | None,
        value_unit: str | None,
    ) -> None:
        self.observation_cache = observation_cache
        self.period = period
        self.unit_resolver = unit_resolver
        self.value_unit = value_unit
        self.snapshots: dict[
            str, tuple[tuple[str, ...], dict[str, TimeSeries], dict[str, str]]
        ] = {}
        self.latest: dict[tuple[str, ...], str] = {}
        self.fetched_at: dict[str, datetime] = {}
        self.fetch_lock = Lock()

    def load(
        self, symbols: list[str], snapshot: str | None = None, refresh: bool = False
    ) -> tuple[str, dict[str, TimeSeries], dict[str, str]]:
        with self.fetch_lock:
            key = tuple(symbols)
            if snapshot is not None:
                record = self.snapshots.get(snapshot)
                if record is None or record[0] != key:
                    raise ValueError(
                        "This data snapshot has expired. Use Refresh data."
                    )
                return snapshot, record[1], record[2]
            token = self.latest.get(key)
            if not refresh and token in self.snapshots:
                record = self.snapshots[token]
                return token, record[1], record[2]
            fetched = self.observation_cache.load(symbols, self.period, refresh=refresh)
            units = {
                name: self.unit_resolver(name)
                if self.unit_resolver
                else self.value_unit or "USD"
                for name in fetched
            }
            if not fetched or not any(fetched.values()):
                raise ValueError("No observations returned for these source inputs.")
            if len(self.snapshots) >= 8:
                expired = next(iter(self.snapshots))
                old_key = self.snapshots.pop(expired)[0]
                self.fetched_at.pop(expired, None)
                if self.latest.get(old_key) == expired:
                    self.latest.pop(old_key)
            token = uuid4().hex
            self.snapshots[token] = (key, fetched, units)
            assert self.observation_cache.fetched_at is not None
            self.fetched_at[token] = self.observation_cache.fetched_at
            self.latest[key] = token
            return token, fetched, units
