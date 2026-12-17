"""``csv --time-axis trading``: US sessions from the NYSE calendar."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import nan
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from typer.testing import CliRunner

from termseries.cli.app import app
from termseries.timeseries.trading import (
    check_in_sessions,
    us_clock,
    us_extended_sessions,
    us_regular_sessions,
)

UTC = timezone.utc
NEW_YORK = ZoneInfo("America/New_York")


def ny(day: str, clock: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=NEW_YORK)


def bars(day: str, start: str = "09:30", end: str = "16:00", minutes: int = 15):
    """Bars every *minutes* from *start* to *end* (both included) on one day."""
    stamp, last = ny(day, start), ny(day, end)
    found = []
    while stamp <= last:
        found.append(stamp.astimezone(UTC))
        stamp += timedelta(minutes=minutes)
    return found


# Mon 23 to Fri 27 Nov 2026: Thanksgiving (Thu 26) is closed, Fri 27 closes at 13:00.
WEEK = ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27"]


def week_series() -> dict[str, list[tuple[datetime, float]]]:
    stamps = [
        s
        for day in WEEK
        for s in bars(day, end="13:00" if day == "2026-11-27" else "16:00")
    ]
    return {"S&P 500": [(s, 100.0 + i) for i, s in enumerate(stamps)]}


def test_calendar_knows_the_holiday_and_the_half_day() -> None:
    days = us_regular_sessions(
        datetime(2026, 11, 23).date(), datetime(2026, 11, 30).date()
    )
    opened = [a.astimezone(NEW_YORK).strftime("%a %d") for a, _ in days]
    assert opened == ["Mon 23", "Tue 24", "Wed 25", "Fri 27", "Mon 30"]
    closes = {a.astimezone(NEW_YORK).day: b.astimezone(NEW_YORK).hour for a, b in days}
    assert closes[27] == 13 and closes[25] == 16


def test_extended_sessions_run_from_four_to_eight() -> None:
    first, last = datetime(2026, 11, 25).date(), datetime(2026, 11, 27).date()
    spans = [
        (
            a.astimezone(NEW_YORK).strftime("%H:%M"),
            b.astimezone(NEW_YORK).strftime("%H:%M"),
        )
        for a, b in us_extended_sessions(first, last)
    ]
    assert spans == [
        ("04:00", "20:00"),
        ("04:00", "17:00"),
    ]  # the half day ends at 17:00


def test_no_gap_over_nights_weekends_and_the_holiday() -> None:
    series = week_series()
    clock = us_clock(series)
    positions = clock.positions([t for t, _ in series["S&P 500"]])
    steps = {round(b - a) for a, b in zip(positions, positions[1:], strict=False)}
    # Every step is one 15-minute bar, also across the close/open of the next session.
    assert steps == {0, 900}
    assert positions[-1] == pytest.approx(
        (3 * 6.5 + 3.5) * 3600  # three full days and the 3.5-hour half day
    )


def test_missing_bars_inside_the_session_stay_visible() -> None:
    series = week_series()
    points = series["S&P 500"]
    del points[10:14]  # an hour without bars on the first day
    clock = us_clock(series)
    positions = clock.positions([t for t, _ in points])
    assert max(b - a for a, b in zip(positions, positions[1:], strict=False)) == 5 * 900


def test_session_edges_are_inside() -> None:
    series = {
        "x": [
            (ny("2026-11-24", "09:30").astimezone(UTC), 1.0),
            (ny("2026-11-24", "16:00").astimezone(UTC), 2.0),
        ]
    }
    check_in_sessions(
        series,
        us_regular_sessions(
            datetime(2026, 11, 24).date(), datetime(2026, 11, 24).date()
        ),
    )


@pytest.mark.parametrize(
    ("moment", "where"),
    [
        (ny("2026-11-28", "11:00"), "Saturday"),
        (ny("2026-11-26", "11:00"), "the holiday"),
        (ny("2026-11-24", "16:01"), "after the close"),
        (ny("2026-11-24", "09:29"), "before the open"),
        (ny("2026-11-27", "14:00"), "after the half-day close"),
        (ny("2026-11-22", "03:00"), "before the first session"),
    ],
)
def test_values_outside_the_sessions_are_refused(moment: datetime, where: str) -> None:
    series = week_series()
    series["btc"] = [(moment.astimezone(UTC), 5.0)]
    with pytest.raises(ValueError, match="outside the US trading sessions") as raised:
        us_clock(series)
    assert "'btc'" in str(raised.value), where


def test_a_round_the_clock_series_is_refused() -> None:
    stamp = ny("2026-11-24", "00:00").astimezone(UTC)
    series = {"btc": [(stamp + timedelta(hours=i), float(i)) for i in range(48)]}
    with pytest.raises(ValueError, match="outside the US trading sessions"):
        us_clock(series)


def test_missing_values_are_not_observations() -> None:
    series = week_series()
    series["gap"] = [(ny("2026-11-28", "11:00").astimezone(UTC), nan)]
    us_clock(series)  # a NaN on a Saturday is no value, so nothing to refuse


def test_extended_hours_accept_pre_market_and_after_hours_bars() -> None:
    stamps = bars("2026-11-24", "04:00", "20:00", minutes=60)
    series = {"^IXIC": [(s, 1.0) for s in stamps]}
    with pytest.raises(ValueError, match="--extended-hours"):
        us_clock(series)
    clock = us_clock(series, extended_hours=True)
    assert clock.position(stamps[-1]) == 16 * 3600


def test_bounds_widen_the_clock_for_older_timestamps() -> None:
    series = week_series()
    older = ny("2026-11-20", "10:00").astimezone(UTC)  # a Friday before the data
    clock = us_clock(
        series,
        bounds=(
            ny("2026-11-19", "09:30").astimezone(UTC),
            ny("2026-11-27", "13:00").astimezone(UTC),
        ),
    )
    # Thursday and Friday before: the closure in between is already removed.
    assert clock.position(older) == pytest.approx(
        clock.position(ny("2026-11-20", "09:30").astimezone(UTC)) + 1800
    )


# --- command line --------------------------------------------------------------------


@pytest.fixture
def indices_csv(tmp_path: Path) -> Path:
    path = tmp_path / "indices.csv"
    lines = ["timestamp,S&P 500,Nasdaq"]
    for i, (stamp, value) in enumerate(week_series()["S&P 500"]):
        lines.append(f"{stamp:%Y-%m-%dT%H:%M:%SZ},{value},{value * 3 + i % 4}")
    path.write_text("\n".join(lines) + "\n")
    return path


WINDOW = ("--from", "2026-11-24T00:00:00Z", "--to", "2026-11-27T23:00:00Z")
TRADING = ("--time-axis", "trading", "--market", "us")


def run(*args: str):
    return CliRunner().invoke(app, ["--no-config", *args])


def test_cli_png_with_right_axis_and_window(indices_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "chart.png"
    result = run(
        "--output",
        str(out),
        "--right",
        "indices.Nasdaq",
        "--right-unit",
        "points",
        "csv",
        str(indices_csv),
        *WINDOW,
        *TRADING,
    )
    assert result.exit_code == 0, result.output
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_cli_html_has_trading_positions_and_clock_meta(
    indices_csv: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("plotly")
    from termseries.browser import html as html_module

    built = []
    real = html_module.build_figure

    def capture(*args, **kwargs):
        built.append(real(*args, **kwargs))
        return built[-1]

    monkeypatch.setattr(html_module, "build_figure", capture)
    out = tmp_path / "chart.html"
    result = run(
        "--backend", "plotly", "--output", str(out),
        "--right", "indices.Nasdaq", "--tz", "America/New_York",
        "csv", str(indices_csv), *WINDOW, *TRADING,
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    (fig,) = built
    xs = [float(x) for x in fig.data[0].x]
    # Wed 25 close to Fri 27 open: no jump in the positions.
    assert max(b - a for a, b in zip(xs, xs[1:], strict=False)) <= 900
    assert fig.data[1].yaxis == "y2"
    assert fig.layout.meta["trading"] is True
    assert len(fig.layout.meta["closed"]) == 2  # Tue to Wed, and over Thanksgiving


def test_cli_refuses_a_series_outside_the_sessions(tmp_path: Path) -> None:
    path = tmp_path / "btc.csv"
    path.write_text("timestamp,btc\n2026-11-28T10:00:00Z,1\n2026-11-28T11:00:00Z,2\n")
    result = run(
        "--output",
        str(tmp_path / "x.png"),
        "csv",
        str(path),
        "--time-axis",
        "trading",
        "--market",
        "us",
    )
    assert result.exit_code == 1
    assert "outside the US trading sessions" in result.output
    assert not (tmp_path / "x.png").exists()


def test_cli_needs_market_and_rejects_options_without_trading(
    indices_csv: Path, tmp_path: Path
) -> None:
    missing = run(
        "--output",
        str(tmp_path / "a.png"),
        "csv",
        str(indices_csv),
        "--time-axis",
        "trading",
    )
    assert missing.exit_code != 0 and "--market" in missing.output
    alone = run(
        "--output", str(tmp_path / "b.png"), "csv", str(indices_csv), "--market", "us"
    )
    assert alone.exit_code != 0 and "--time-axis trading" in alone.output
    mode = run(
        "--mode",
        "relative",
        "--output",
        str(tmp_path / "c.png"),
        "csv",
        str(indices_csv),
        "--time-axis",
        "trading",
        "--market",
        "us",
    )
    assert mode.exit_code != 0 and "mode" in mode.output.lower()


def test_cli_extended_hours(tmp_path: Path) -> None:
    path = tmp_path / "ext.csv"
    rows = ["timestamp,x"] + [
        f"{s:%Y-%m-%dT%H:%M:%SZ},{i}"
        for i, s in enumerate(bars("2026-11-24", "04:00", "20:00", 60))
    ]
    path.write_text("\n".join(rows) + "\n")
    plain = run(
        "--output",
        str(tmp_path / "p.png"),
        "csv",
        str(path),
        "--time-axis",
        "trading",
        "--market",
        "us",
    )
    assert plain.exit_code == 1 and "--extended-hours" in plain.output
    ok = run(
        "--output",
        str(tmp_path / "e.png"),
        "csv",
        str(path),
        "--time-axis",
        "trading",
        "--market",
        "us",
        "--extended-hours",
    )
    assert ok.exit_code == 0, ok.output


@pytest.mark.parametrize("mode", ["indexed", "returns", "drawdown"])
def test_trading_axis_with_transformed_values(indices_csv, tmp_path, mode):
    out = tmp_path / "chart.png"
    result = run(
        "--mode", mode, "--output", str(out), "csv", str(indices_csv), *TRADING
    )
    assert result.exit_code == 0, result.output
    assert out.read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("source", ["csv", "yahoo"])
@pytest.mark.parametrize("options", [("-i",), ("--mode", "rank")])
def test_shared_trading_restrictions(indices_csv, source, options):
    args = (
        ("csv", str(indices_csv), *TRADING)
        if source == "csv"
        else ("yahoo", "AAPL", "--time-axis", "trading")
    )
    result = run(*options, *args)
    assert result.exit_code == 2, result.output
    assert "--time-axis trading" in result.output
