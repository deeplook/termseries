"""CLI value parsing and time-range validation."""

from __future__ import annotations

import re
from datetime import datetime, timezone

import typer

from termseries.chart.modes.seasonal import parse_cycle
from termseries.timeseries.periods import (
    parse_time_bound,
    parse_user_period,
    resolve_tz,
)
from termseries.timeseries.resampling import resample_series
from termseries.timeseries.windows import fetch_window

_VALID_THEMES = frozenset({"dark", "light", "auto"})
_VALID_OUTPUTS = frozenset({"auto", "inline", "pane", "-"})
_VALID_PROTOCOLS = frozenset({"auto", "kitty", "iterm2", "sixel"})


def _validate_legend_locations(
    left: str, right_axis: str, *, has_right: bool, legend: bool, mode: str
) -> None:
    """Reject legend locations that cannot work together or with the chart."""
    from termseries.chart.legends import corner

    if left == "auto" and right_axis == "auto":
        return
    if right_axis != "auto" and not has_right:
        raise typer.BadParameter(
            "--right-legend-loc requires --right (or Home Assistant series "
            "in two units)."
        )
    if not legend:
        raise typer.BadParameter("Legend locations cannot be used with --no-legend.")
    if mode in ("rank", "aligned", "ridge"):
        raise typer.BadParameter(
            "Legend locations cannot be used with --mode rank, aligned or ridge."
        )
    if "below" in (left, right_axis) and {left, right_axis} - {"below", "auto"}:
        raise typer.BadParameter(
            "below places both legends under the plot; use it for both or leave "
            "the other one auto."
        )
    first, second = corner(left, "left"), corner(right_axis, "right")
    if first is not None and first == second:
        raise typer.BadParameter(
            f"--legend-loc and --right-legend-loc both name {first}."
        )


def _parse_ratio(value: str) -> tuple[int, int]:
    """Parse ratio strings like ``"4:1"`` or ``"16:10"`` into ``(w, h)``."""
    s = value.strip()
    parts = s.split(":")
    if len(parts) != 2:
        raise typer.BadParameter('ratio must look like "4:1" or "16:10"')
    w_s, h_s = (p.strip() for p in parts)
    if not w_s or not h_s:
        raise typer.BadParameter('ratio must look like "4:1" or "16:10"')
    try:
        w = int(w_s)
        h = int(h_s)
    except ValueError as e:
        raise typer.BadParameter('ratio must use integers like "4:1"') from e
    if w <= 0 or h <= 0:
        raise typer.BadParameter("ratio components must be positive")
    if max(w, h) / min(w, h) > 100:
        raise typer.BadParameter(
            "ratio is too extreme (max 100:1) -- it would degenerate the "
            "figure to a near-zero-height/width image"
        )
    return w, h


# Public APIs that rate-limit clients; local files and a user's own server do not.
_REMOTE_SOURCES = ("yahoo", "polymarket")
_MIN_REMOTE_RELOAD = 30


def _reload_minimum(source: str | None) -> int:
    """Return the shortest auto-reload interval for a source, or 0 for any."""
    return _MIN_REMOTE_RELOAD if source in _REMOTE_SOURCES else 0


def _parse_reload(value: str) -> int:
    """Accept integer seconds or a positive integer with s/m/h/d suffix."""
    if value == "0":
        return 0
    match = re.fullmatch(r"([0-9]+)([smhd]?)", value)
    if match and int(match[1]) > 0:
        return int(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]]
    raise typer.BadParameter(
        "Use 0 (off), positive integer seconds, or a duration such as 30s, 5m, 1h, 1d."
    )


def _validate_period(value: str | None) -> str | None:
    """Typer callback that validates a free-form period string."""
    if value is None:
        return None
    try:
        parse_user_period(value)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    return value


def _resolve_pixel_size(
    ratio: tuple[int, int] | None,
    width: int | None,
    height: int | None,
) -> tuple[int, int] | None:
    """Resolve requested pixel dimensions, using the selected chart ratio."""
    if width is None and height is None:
        return None
    ratio_w, ratio_h = ratio or (4, 1)
    if width is None:
        assert height is not None
        width = max(1, round(height * ratio_w / ratio_h))
    elif height is None:
        height = max(1, round(width * ratio_h / ratio_w))
    elif ratio is not None and abs(width / height - ratio_w / ratio_h) > 0.01:
        raise typer.BadParameter(
            "--width and --height do not match --ratio; omit --ratio to set both "
            "dimensions."
        )
    return width, height


def _validate_first(value: str | None) -> str | None:
    """Validate a fixed duration for a data-anchored ``--first`` window."""
    if value is None:
        return None
    try:
        duration = parse_user_period(value)
    except ValueError as exc:
        raise typer.BadParameter("Use a duration such as 7d, 2w, or 3mo.") from exc
    if value in {"max", "auto", "ytd", "mtd", "wtd", "dtd", "htd"} or duration is None:
        raise typer.BadParameter("Use a duration such as 7d, 2w, or 3mo.")
    return value


def _parse_time_bound(
    value: str, *, now: datetime, tz: str, round_up: bool = False
) -> datetime:
    """Typer wrapper around :func:`termseries.timeseries.periods.parse_time_bound`."""
    try:
        return parse_time_bound(value, now=now, tz=resolve_tz(tz), round_up=round_up)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


def _resolve_time_range(
    last: str | None,
    first: str | None,
    from_: str | None,
    to: str | None,
    *,
    default_last: str,
    tz: str,
) -> tuple[str, str, tuple[datetime | None, datetime | None] | None, str | None]:
    """Return fetch period, display label, and optional explicit bounds."""
    selected = sum(value is not None for value in (last, first, from_, to))
    if first is not None and selected > 1:
        raise typer.BadParameter(
            "Use --first by itself, not with --last or --from/--to."
        )
    if last is not None and (from_ is not None or to is not None):
        raise typer.BadParameter("Use either --last or --from/--to, not both.")
    if first is not None:
        return "max", f"first {first}", None, first
    if from_ is None and to is None:
        resolved_last = last or default_last
        return resolved_last, resolved_last, None, None
    now = datetime.now(timezone.utc)
    start = _parse_time_bound(from_, now=now, tz=tz) if from_ else None
    # An omitted --to stays None (open-ended, "up to now") rather than being
    # frozen to *now* here -- _run_source's own filtering already treats a
    # None upper bound as "no cap", and the interactive TUI's --from/--to
    # mechanism relies on None meaning "recompute up to now on every fetch"
    # rather than a stale timestamp from whenever the CLI was invoked.
    end = _parse_time_bound(to, now=now, tz=tz, round_up=True) if to else None
    effective_end = end if end is not None else now
    if start is not None and start > effective_end:
        raise typer.BadParameter("--from must not be later than --to.")
    label = f"{from_ or 'start'}..{to or 'now'}"
    fetch_period = fetch_window((start, end), now)
    return fetch_period, label, (start, end), None


def _validate_resample(value: str | None) -> str | None:
    """Validate a positive fixed-width interval for CSV resampling."""
    if value is None:
        return None
    try:
        resample_series([], value)
    except ValueError as exc:
        raise typer.BadParameter(
            f"Use a positive duration such as 1m, 5m, or 1h. {exc}"
        ) from exc
    return value


def _validate_tz(value: str) -> str:
    """Typer callback that validates the --tz option.

    Catches ``ValueError`` (malformed key) and ``LookupError`` (unknown IANA
    zone, e.g. ``ZoneInfoNotFoundError``) so a bad --tz value fails cleanly
    at option-parsing time instead of crashing deep inside rendering.
    """
    try:
        resolve_tz(value)
    except (ValueError, LookupError) as exc:
        raise typer.BadParameter(
            f'{value!r} is not "UTC", "local", or a valid IANA zone name '
            "(e.g. Europe/Berlin)."
        ) from exc
    return value


def _validate_theme(value: str | None) -> str | None:
    """Typer callback that validates the --theme option."""
    if value is not None and value not in _VALID_THEMES:
        raise typer.BadParameter('theme must be "dark", "light", or "auto"')
    return value


def _validate_protocol(value: str | None) -> str | None:
    """Typer callback that validates the --protocol option."""
    if value is not None and value not in _VALID_PROTOCOLS:
        raise typer.BadParameter(
            'protocol must be "auto", "kitty", "iterm2", or "sixel"'
        )
    return value


def _validate_output(value: str | None) -> str | None:
    """Typer callback that validates the --output option.

    Keywords "auto", "inline", "pane", and "-" are reserved; any other value is treated
    as a file path and accepted as-is.
    """
    return value


def _validate_gaps(value: str) -> str:
    """Typer callback that validates the --gaps option."""
    if value in ("connect", "show"):
        return value
    try:
        td = parse_user_period(value)
        if td is None:
            msg = "Invalid gaps value. Use 'connect', 'show', or a duration."
            raise typer.BadParameter(msg)
    except ValueError as exc:
        msg = f"Invalid gaps value {value!r}. Use 'connect', 'show', or a duration."
        raise typer.BadParameter(msg) from exc
    return value


def _validate_cycle(value: str | None) -> str | None:
    """Typer callback that validates the --cycle option in isolation.

    Cross-validation against --mode (--cycle requires --mode seasonal, and
    defaults to "year" when omitted under --mode seasonal) happens in
    ``main()`` once both option values are available.
    """
    if value is None:
        return None
    try:
        parse_cycle(value)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    return value
