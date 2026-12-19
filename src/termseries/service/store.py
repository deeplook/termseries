"""Keep fetched series and charts under names that follow from the request."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from termseries.cli.reports import SOURCES
from termseries.types import TimeSeries

_FORMAT = 1
_REFERENCE = re.compile(
    rf"({'|'.join(SOURCES)})/[A-Za-z0-9_.^=-]{{1,48}}-[0-9a-f]{{10}}"
)


@dataclass(frozen=True)
class Dataset:
    """Everything one fetch returned, with what is needed to label a chart."""

    reference: str
    item: str
    period: str
    tz: str
    interval: str
    fetched_at: datetime
    series: dict[str, TimeSeries]
    units: dict[str, str]


def digest(request: Mapping[str, Any]) -> str:
    payload = json.dumps([_FORMAT, request], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:10]


def readable(text: str, limit: int) -> str:
    """Reduce a name to characters that are safe in a path and a reference."""
    name = re.sub(r"[^A-Za-z0-9_.^=-]+", "_", text).strip("._-")[:limit]
    return name or "series"


class Store:
    """A directory of series and charts that can be deleted at any time."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()

    def _write(self, path: Path, data: bytes) -> None:
        """Replace *path* at once, so that a reader never sees half a file."""
        if not self.root.exists():
            # Sensor values and notes are private, and none of this belongs in git.
            # An existing directory may hold other files, so leave that one alone.
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            (self.root / ".gitignore").write_text("*\n", encoding="utf-8")
        for parent in reversed(path.relative_to(self.root).parents[:-1]):
            (self.root / parent).mkdir(mode=0o700, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(data)
                stream.close()
                os.replace(temporary, path)
            except BaseException:
                stream.close()
                temporary.unlink(missing_ok=True)
                raise

    def _path(self, reference: str) -> Path:
        if not _REFERENCE.fullmatch(reference):
            raise ValueError(f"Invalid reference {reference!r}. Use one from fetch.")
        source, name = reference.split("/")
        return self.root / "series" / source / f"{name}.json"

    def save(self, dataset: Dataset) -> None:
        record = {
            "format": _FORMAT,
            "item": dataset.item,
            "period": dataset.period,
            "tz": dataset.tz,
            "interval": dataset.interval,
            "fetched_at": dataset.fetched_at.isoformat(),
            "units": dataset.units,
            "series": {
                name: [
                    [stamp.astimezone(timezone.utc).isoformat(), value]
                    for stamp, value in points
                ]
                for name, points in dataset.series.items()
            },
        }
        data = json.dumps(record, ensure_ascii=False, allow_nan=False).encode()
        self._write(self._path(dataset.reference), data)

    def load(self, reference: str) -> Dataset | None:
        """The stored result, or ``None`` if it is missing or unreadable."""
        path = self._path(reference)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["format"] != _FORMAT:
                return None
            return Dataset(
                reference=reference,
                item=record["item"],
                period=record["period"],
                tz=record["tz"],
                interval=record["interval"],
                fetched_at=datetime.fromisoformat(record["fetched_at"]),
                units=record["units"],
                series={
                    name: [(datetime.fromisoformat(t), float(v)) for t, v in points]
                    for name, points in record["series"].items()
                },
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def save_chart(self, name: str, png: bytes) -> Path:
        path = self.root / "charts" / f"{name}.png"
        self._write(path, png)
        return path


@dataclass(frozen=True)
class Selection:
    """Series picked from one or more datasets, with unique names."""

    series: dict[str, TimeSeries]
    units: dict[str, str]
    datasets: tuple[Dataset, ...]


def select(
    store: Store, references: Sequence[str], names: Sequence[str] | None
) -> Selection:
    """Load *references* and keep the series in *names*, or all of them."""
    if not references:
        raise ValueError("Give at least one reference returned by fetch.")
    datasets = []
    for reference in dict.fromkeys(references):
        dataset = store.load(reference)
        if dataset is None:
            raise ValueError(f"Nothing is stored for {reference!r}. Call fetch first.")
        datasets.append(dataset)
    series: dict[str, TimeSeries] = {}
    units: dict[str, str] = {}
    for dataset in datasets:
        for name, points in dataset.series.items():
            # The same ticker can come from two fetches, such as two periods.
            label = name if name not in series else f"{name} ({dataset.period})"
            if label in series:
                label = f"{name} ({dataset.reference})"
            series[label] = points
            units[label] = dataset.units[name]
    if names:
        unknown = [name for name in names if name not in series]
        if unknown:
            raise ValueError(
                f"Series not found: {', '.join(unknown)} "
                f"(available: {', '.join(series)})."
            )
        series = {name: series[name] for name in names}
    return Selection(series, {name: units[name] for name in series}, tuple(datasets))
