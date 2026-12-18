"""Home Assistant data source for termseries.

Fetches sensor history from a running Home Assistant instance via the
REST API.  Connection is configured through environment variables:

- ``HASS_SERVER`` – base URL (e.g. ``http://homeassistant.local:8123``)
- ``HASS_TOKEN``  – long-lived access token
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Collection
from datetime import datetime, timezone, tzinfo
from typing import Any

import requests

from termseries.timeseries.periods import filter_period, parse_period, resolve_tz
from termseries.timeseries.timestamps import parse_timestamp
from termseries.types import TimeSeries

# ---------------------------------------------------------------------------
# Low-level HTTP helper
# ---------------------------------------------------------------------------


def _credentials() -> tuple[str, str]:
    """The server URL, without a trailing slash, and the access token."""
    base_url = os.environ.get("HASS_SERVER")
    token = os.environ.get("HASS_TOKEN")
    if not base_url or not token:
        raise RuntimeError(
            "HASS_SERVER and HASS_TOKEN environment variables must be set."
        )
    return base_url.rstrip("/"), token


def _hass_request(path: str) -> Any:
    """Send an authenticated GET to the Home Assistant REST API.

    Returns the parsed JSON body.  Raises ``RuntimeError`` on missing env
    vars, connection errors, or non-200 responses.
    """
    base_url, token = _credentials()
    url = f"{base_url}{path}"

    try:
        resp = requests.get(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            timeout=15,
        )
    except requests.ConnectionError as exc:
        raise RuntimeError(
            f"Failed to connect to Home Assistant at {url}: {exc}"
        ) from exc

    if resp.status_code != 200:
        raise RuntimeError(
            f"Home Assistant API returned HTTP {resp.status_code} for {path}"
        )
    return resp.json()


# ---------------------------------------------------------------------------
# Entity ID pattern expansion
# ---------------------------------------------------------------------------

_PATTERN_CHARS = re.compile(r"[*?]")


def _is_pattern(entity_id: str) -> bool:
    return bool(_PATTERN_CHARS.search(entity_id))


def _pattern_to_regex(pattern: str) -> re.Pattern[str]:
    """Build an unanchored regex from a shell-glob-like pattern.

    ``*`` matches any run of characters and ``?`` matches a single
    character; everything else is matched literally. Unlike ``fnmatch``,
    the match is *not* anchored to the full entity ID, so a pattern like
    ``sensor.*battery_level`` also matches a trailing suffix such as
    ``sensor.phone_battery_level_2``.
    """
    parts = re.split(r"([*?])", pattern)
    regex = "".join(
        ".*" if part == "*" else "." if part == "?" else re.escape(part)
        for part in parts
    )
    return re.compile(regex)


def expand_entities(entity_ids: list[str]) -> list[str]:
    """Expand glob-style patterns (``*``, ``?``) against live HA entity IDs.

    Literal entity IDs (no wildcard characters) pass through unchanged.
    Patterns are resolved against the full list of entities currently known
    to Home Assistant, in one ``/api/states`` request shared across all
    patterns. Raises ``RuntimeError`` if a pattern matches nothing.
    """
    all_ids: list[str] = []
    if any(_is_pattern(e) for e in entity_ids):
        states = _hass_request("/api/states")
        all_ids = sorted(s["entity_id"] for s in states)

    resolved: list[str] = []
    seen: set[str] = set()
    for raw in entity_ids:
        eid = raw.strip()
        if _is_pattern(eid):
            regex = _pattern_to_regex(eid)
            matches = [m for m in all_ids if regex.search(m)]
            if not matches:
                raise RuntimeError(f"No entities matched pattern {eid!r}.")
            for m in matches:
                if m not in seen:
                    seen.add(m)
                    resolved.append(m)
        elif eid not in seen:
            seen.add(eid)
            resolved.append(eid)

    return resolved


# ---------------------------------------------------------------------------
# Entity history
# ---------------------------------------------------------------------------


def _window_start(period: str, now: datetime, tz: tzinfo | None) -> datetime:
    """The start of the *period* that ends at *now*."""
    delta = parse_period(period, tz=tz)
    if delta is None:
        # "max" — request a very large window (10 years)
        return datetime(2015, 1, 1, tzinfo=timezone.utc)
    return now - delta


def _fetch_hass_entity(
    entity_id: str,
    period: str,
    *,
    reference: datetime | None = None,
    tz: tzinfo | None = timezone.utc,
) -> TimeSeries:
    """Fetch history for a single HA entity and return a sorted TimeSeries.

    *period* is a :class:`LastPeriod` value string (e.g. ``"7d"``).
    *reference* anchors both the request window and the final trim; pass
    the same value across entities in one call so they share a range.
    *tz* controls which timezone to-date periods (ytd/mtd/etc) anchor
    their calendar boundary in -- it must also bound the request window
    here, not just the final trim, or the boundary shift would have
    already discarded data the trim needs.
    """
    now = reference if reference is not None else datetime.now(tz=timezone.utc)
    start = _window_start(period, now, tz)

    start_iso = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    end_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    path = (
        f"/api/history/period/{start_iso}"
        f"?end_time={end_iso}"
        f"&filter_entity_id={entity_id}"
        f"&minimal_response&no_attributes&significant_changes_only"
    )

    data = _hass_request(path)

    # HA returns a list of lists; first (and only when filtering by one
    # entity) element is the list of state-change objects.
    if not data or not data[0]:
        raise RuntimeError(
            f"No history data for entity {entity_id} in period {period}."
        )

    points: TimeSeries = []
    for entry in data[0]:
        state_str = entry.get("state", "")
        try:
            value = float(state_str)
        except (ValueError, TypeError):
            # Skip non-numeric states like "unavailable", "unknown", etc.
            continue

        dt = parse_timestamp(entry["last_changed"])
        points.append((dt, value))

    if not points:
        raise RuntimeError(
            f"No numeric states for entity {entity_id} in period {period}."
        )

    points.sort(key=lambda r: r[0])

    # The HA history API includes the state at the period start as the first
    # entry, with ``last_changed`` set to when that state was *actually* set —
    # which can be well before ``start``.  Drop any such stale points so the
    # chart doesn't show an artifact (a diagonal line from a stale value).
    points = [(dt, v) for dt, v in points if dt >= start]

    result = filter_period(points, period, reference=now, tz=tz)
    if not result:
        raise RuntimeError(
            f"No data for entity {entity_id} left after trimming to period {period}."
        )
    return result


# ---------------------------------------------------------------------------
# Unit detection
# ---------------------------------------------------------------------------


def _detect_unit(entity_id: str) -> str:
    """Return the ``unit_of_measurement`` attribute for *entity_id*.

    Falls back to ``"value"`` when the attribute is absent.
    """
    data = _hass_request(f"/api/states/{entity_id}")
    return (data.get("attributes") or {}).get("unit_of_measurement") or "value"


# ---------------------------------------------------------------------------
# Public fetch function
# ---------------------------------------------------------------------------


def _series_label(entity_id: str, state: dict[str, Any], taken: Collection[str]) -> str:
    """The label of an entity's series: its friendly name, made unique."""
    label = (state.get("attributes") or {}).get("friendly_name") or entity_id
    # Entities that share a friendly name must not overwrite one another.
    return f"{label} ({entity_id})" if label in taken else str(label)


def hass_series_units(entity_ids: list[str]) -> dict[str, str]:
    """The unit of each series :func:`fetch_hass_series` returns, by its label.

    Entities without a ``unit_of_measurement`` are left out.
    """
    units: dict[str, str] = {}
    labels: set[str] = set()
    for eid in expand_entities(entity_ids):
        state = _hass_request(f"/api/states/{eid}")
        label = _series_label(eid, state, labels)
        labels.add(label)
        unit = (state.get("attributes") or {}).get("unit_of_measurement")
        if unit:
            units[label] = str(unit)
    return units


def fetch_hass_series(
    entity_ids: list[str], period: str, *, tz: str = "UTC"
) -> dict[str, TimeSeries]:
    """Fetch HA sensor history and return labelled time-series data.

    Conforms to the ``fetch_fn`` signature used by the TUI and CLI.
    Labels use the ``friendly_name`` attribute when available, falling
    back to the raw *entity_id*. Entity IDs may include glob-style
    patterns (``*``, ``?``); see :func:`expand_entities`. *tz* controls
    which timezone to-date periods (ytd/mtd/wtd/dtd/htd) anchor their
    calendar boundary in.
    """
    result: dict[str, TimeSeries] = {}
    reference = datetime.now(tz=timezone.utc)
    resolved_tz = resolve_tz(tz)

    for eid in expand_entities(entity_ids):
        series = _fetch_hass_entity(eid, period, reference=reference, tz=resolved_tz)

        state_data = _hass_request(f"/api/states/{eid}")
        result[_series_label(eid, state_data, result)] = series

    return result


# ---------------------------------------------------------------------------
# Long-term statistics
# ---------------------------------------------------------------------------
#
# The history API only knows the recorder's raw states, which Home Assistant
# purges after ``purge_keep_days`` (10 by default). Hourly statistics of sensors
# with a state class are kept for good, but only the websocket API serves them.

STATISTIC_PERIODS = ("hour", "day", "week", "month")
_MAX_MESSAGE = 256 * 2**20  # bytes
STATISTIC_TYPES = ("mean", "min", "max", "state", "sum")


def _hass_websocket(command: dict[str, Any]) -> Any:
    """Send *command* over the Home Assistant websocket API; return its result.

    Raises ``RuntimeError`` when ``websockets`` is missing, the server cannot
    be reached, the token is refused or the command fails.
    """
    base_url, token = _credentials()
    try:
        from websockets.exceptions import WebSocketException
        from websockets.sync.client import connect
    except ImportError as exc:
        raise RuntimeError(
            "Statistics need the websockets package: pip install 'termseries[hass]'."
        ) from exc

    scheme, _, rest = base_url.partition("://")
    url = f"{'wss' if scheme == 'https' else 'ws'}://{rest}/api/websocket"
    try:
        # Months of hourly statistics for several sensors exceed the default
        # limit of 1 MiB per message.
        with connect(url, open_timeout=15, max_size=_MAX_MESSAGE) as websocket:
            websocket.recv(timeout=15)  # auth_required
            websocket.send(json.dumps({"type": "auth", "access_token": token}))
            if json.loads(websocket.recv(timeout=15)).get("type") != "auth_ok":
                raise RuntimeError("Home Assistant refused the access token.")
            websocket.send(json.dumps({"id": 1, **command}))
            while True:
                reply = json.loads(websocket.recv(timeout=60))
                if reply.get("id") == 1:
                    break
    except (OSError, WebSocketException) as exc:
        raise RuntimeError(
            f"Failed to read from Home Assistant at {url}: {exc}"
        ) from exc
    if not reply.get("success"):
        error = reply.get("error") or {}
        raise RuntimeError(
            f"Home Assistant rejected {command['type']}: "
            f"{error.get('message', 'unknown error')}"
        )
    return reply["result"]


def fetch_hass_statistics(
    entity_ids: list[str],
    period: str,
    *,
    tz: str = "UTC",
    resolution: str = "hour",
    kind: str = "mean",
) -> dict[str, TimeSeries]:
    """Fetch long-term statistics and return them like :func:`fetch_hass_series`.

    One point per *resolution* bucket (hour, day, week or month), holding the
    bucket's *kind*: mean, min, max, state or sum. Series carry the same labels
    as the raw history. Only sensors with a state class have statistics.
    """
    resolved = expand_entities(entity_ids)
    resolved_tz = resolve_tz(tz)
    now = datetime.now(tz=timezone.utc)
    start = _window_start(period, now, resolved_tz)
    result = _hass_websocket(
        {
            "type": "recorder/statistics_during_period",
            "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "statistic_ids": resolved,
            "period": resolution,
            "types": [kind],
        }
    )
    series: dict[str, TimeSeries] = {}
    for eid in resolved:
        points = [
            (datetime.fromtimestamp(row["start"] / 1000, tz=timezone.utc), row[kind])
            for row in result.get(eid) or []
            if row.get(kind) is not None
        ]
        points = filter_period(
            [(dt, float(value)) for dt, value in points if dt >= start],
            period,
            reference=now,
            tz=resolved_tz,
        )
        if not points:
            raise RuntimeError(
                f"No {resolution} {kind} statistics for entity {eid} in period "
                f"{period}. Only sensors with a state class have statistics: "
                "measurements such as temperatures have mean, min and max; "
                "totals and counters have state and sum."
            )
        state_data = _hass_request(f"/api/states/{eid}")
        series[_series_label(eid, state_data, series)] = points
    return series
