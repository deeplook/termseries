"""Decide when a watched chart fetches again. Independent of Textual."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from termseries.types import TimeSeries

POLL_SECONDS = 60
#: Home Assistant compiles long-term statistics at most this often.
STATISTICS_SECONDS = 300
MATCHED_MINIMUM = 10
MATCHED_MAXIMUM = 300
#: Failing providers are asked less and less often, up to this interval.
BACKOFF_MAXIMUM = 600

FILE_CHECK_SECONDS = 0.5
#: Rows arriving faster than this share one redraw.
FILE_REDRAW_SECONDS = 1.0
#: How long to wait for the end of a half-written last line.
FILE_SETTLE_SECONDS = 2.0
#: An unreadable file is tried again after this long even if it did not change.
FILE_RETRY_SECONDS = 5.0

Signature = tuple[tuple[int, int, int] | None, ...]


@dataclass(frozen=True)
class WatchPolicy:
    """How a source is kept current: ``poll``, ``matched`` or ``files``.

    ``matched`` follows the spacing of the observations; *interval* is then
    only used while there are too few of them.
    """

    kind: str
    interval: int = POLL_SECONDS


def watch_policy(
    source: str, *, interval: int = 0, statistics: bool = False
) -> WatchPolicy | None:
    """The policy of *source*, or ``None`` if it cannot be watched.

    An *interval* chosen by the user replaces the source's own.
    """
    if source == "csv":
        return WatchPolicy("files")
    if source == "obsidian":
        return None
    if interval:
        return WatchPolicy("poll", interval)
    if source == "hass":
        if statistics:
            return WatchPolicy("poll", STATISTICS_SECONDS)
        return WatchPolicy("matched")
    return WatchPolicy("poll")


def matched_interval(data: dict[str, TimeSeries], default: int = POLL_SECONDS) -> int:
    """Seconds between polls that suit the most active of the series."""
    spacings = []
    for points in data.values():
        times = [stamp for stamp, value in points if math.isfinite(value)][-20:]
        if len(times) >= 3:
            gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]  # noqa: B905
            spacings.append(median(gaps))
    if not spacings:
        return default
    return round(min(MATCHED_MAXIMUM, max(MATCHED_MINIMUM, min(spacings))))


def retry_delay(interval: int, failures: int) -> int:
    """Double the wait after each failure, without ever polling faster."""
    return max(interval, min(BACKOFF_MAXIMUM, interval << min(failures, 10)))


def describe(seconds: int) -> str:
    """A short duration: ``45s``, ``2m`` or ``1m30s``."""
    minutes, rest = divmod(seconds, 60)
    if not minutes:
        return f"{rest}s"
    return f"{minutes}m{rest}s" if rest else f"{minutes}m"


def signature(paths: Sequence[str]) -> Signature:
    """Identify the content of files cheaply; ``None`` marks a missing one.

    The inode tells a file replaced by renaming from the one before it.
    """
    result: list[tuple[int, int, int] | None] = []
    for path in paths:
        try:
            info = Path(path).stat()
        except OSError:
            result.append(None)
        else:
            result.append((info.st_mtime_ns, info.st_size, info.st_ino))
    return tuple(result)


def _ends_with_newline(path: str) -> bool:
    try:
        with open(path, "rb") as stream:
            if not stream.seek(0, 2):
                return True
            stream.seek(-1, 2)
            return stream.read(1) in (b"\n", b"\r")
    except OSError:
        return False


class FileWatcher:
    """Report when watched files changed and look complete enough to read."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.drawn: Signature | None = None
        self.failed: Signature | None = None
        self.last_attempt = -math.inf
        self.changed_at: float | None = None

    def mark_drawn(self, state: Signature) -> None:
        """Record the state read for the chart that is now on screen."""
        self.drawn = state
        self.failed = None
        self.changed_at = None
        self.last_attempt = self.clock()

    def mark_failed(self, state: Signature) -> None:
        self.failed = state
        self.changed_at = None
        self.last_attempt = self.clock()

    def check(self, paths: Sequence[str]) -> Signature | None:
        """Return the new state if the files should be read now, else ``None``."""
        state = signature(paths)
        if state == self.drawn or None in state:
            self.changed_at = None
            return None
        now = self.clock()
        elapsed = now - self.last_attempt
        if elapsed < FILE_REDRAW_SECONDS:
            return None
        if state == self.failed and elapsed < FILE_RETRY_SECONDS:
            return None
        if self.changed_at is None:
            self.changed_at = now
        # A row cut off mid-write can read as a valid but wrong number. Some
        # files never end in a newline, so do not wait for one forever.
        if now - self.changed_at < FILE_SETTLE_SECONDS and not all(
            map(_ends_with_newline, paths)
        ):
            return None
        return state
