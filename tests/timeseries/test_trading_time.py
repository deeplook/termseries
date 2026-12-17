"""Verified Yahoo session windows and a common compressed trading-time axis."""

from datetime import date, datetime, timedelta, timezone
from math import nan
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from termseries.sources.yahoo import yahoo_session_intervals
from termseries.timeseries.trading import (
    TradingClock,
    clock_for_series,
)

UTC = timezone.utc


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def metadata(*, exchange: str = "NMS", kind: str = "EQUITY") -> dict:
    return {
        "exchangeName": exchange,
        "instrumentType": kind,
        "exchangeTimezoneName": "America/New_York",
        "tradingPeriods": {
            "pre": [
                [
                    {
                        "start": int(dt("2026-11-25T09:00").timestamp()),
                        "end": int(dt("2026-11-25T14:30").timestamp()),
                    }
                ],
                [
                    {
                        "start": int(dt("2026-11-27T09:00").timestamp()),
                        "end": int(dt("2026-11-27T14:30").timestamp()),
                    }
                ],
            ],
            "regular": [
                [
                    {
                        "start": int(dt("2026-11-25T14:30").timestamp()),
                        "end": int(dt("2026-11-25T21:00").timestamp()),
                    }
                ],
                [
                    {
                        "start": int(dt("2026-11-27T14:30").timestamp()),
                        "end": int(dt("2026-11-27T18:00").timestamp()),
                    }
                ],
            ],
            "post": [
                [
                    {
                        "start": int(dt("2026-11-25T21:00").timestamp()),
                        "end": int(dt("2026-11-26T01:00").timestamp()),
                    }
                ],
                [
                    {
                        "start": int(dt("2026-11-27T18:00").timestamp()),
                        "end": int(dt("2026-11-28T01:00").timestamp()),
                    }
                ],
            ],
        },
    }


def test_yahoo_sessions_include_pre_regular_post_and_early_close() -> None:
    sessions = yahoo_session_intervals(metadata(), extended=True)
    assert sessions == [
        (dt("2026-11-25T09:00"), dt("2026-11-26T01:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-28T01:00")),
    ]


@pytest.mark.parametrize(
    "meta",
    [
        {},
        metadata(exchange="GER"),
        metadata(kind="CRYPTOCURRENCY"),
        {**metadata(), "tradingPeriods": []},
    ],
)
def test_unsupported_or_missing_metadata_rejected(meta: dict) -> None:
    with pytest.raises(ValueError, match="trading-time|session|exchange"):
        yahoo_session_intervals(meta)


def test_shared_clock_compresses_only_verified_closure() -> None:
    sessions = yahoo_session_intervals(metadata(), extended=True)
    clock = TradingClock(sessions, dt("2026-11-25T10:00"), dt("2026-11-27T20:00"))
    assert clock.position(dt("2026-11-25T10:00")) == 0
    assert clock.position(dt("2026-11-25T11:00")) == 3600
    assert clock.position(dt("2026-11-27T09:00")) == 15 * 3600
    assert clock.position(dt("2026-11-27T10:00")) == 16 * 3600
    assert clock.position(dt("2026-11-25T11:00")) == clock.position(
        dt("2026-11-25T11:00")
    )
    assert clock.at(clock.position(dt("2026-11-27T09:00"))) == dt("2026-11-27T09:00")
    with pytest.raises(ValueError, match="closed"):
        clock.position(dt("2026-11-26T15:00"))


def test_unknown_schedule_interval_is_not_compressed() -> None:
    clock = TradingClock(
        [(dt("2026-11-25T09:00"), dt("2026-11-25T10:00"))],
        dt("2026-11-25T09:00"),
        dt("2026-11-25T12:00"),
    )
    assert clock.position(dt("2026-11-25T12:00")) == 3 * 3600


def test_dst_session_wall_labels_remain_distinct() -> None:
    # The same local wall-clock hour occurs twice during the autumn change.
    a = dt("2026-11-01T05:30")
    b = dt("2026-11-01T06:30")
    clock = TradingClock([(a, b)], a, b)
    assert clock.position(a) != clock.position(b)
    labels = clock.ticks(2, ZoneInfo("America/New_York"))[1]
    assert len(set(labels)) == len(labels)


def test_inverse_across_three_sessions_is_monotone() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, sessions[0][0], sessions[-1][1])
    assert clock.at(3600) == sessions[1][0]
    assert clock.at(7200) == sessions[2][0]
    assert clock.at(7500) == dt("2026-11-30T09:05")
    assert clock.position(clock.at(7500)) == 7500


def test_inverse_across_three_sessions_with_nonzero_origin() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, dt("2026-11-25T09:30"), sessions[-1][1])
    for instant in [
        dt("2026-11-25T09:45"),
        dt("2026-11-27T09:05"),
        dt("2026-11-30T09:05"),
    ]:
        assert clock.at(clock.position(instant)) == instant


def test_inverse_stays_correct_when_axis_begins_after_a_closure() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, dt("2026-11-27T09:30"), sessions[-1][1])
    assert clock.at(clock.position(dt("2026-11-27T09:45"))) == dt("2026-11-27T09:45")
    assert clock.at(clock.position(dt("2026-11-30T09:05"))) == dt("2026-11-30T09:05")


def test_inverse_prefers_next_open_after_two_collapsed_closures() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, sessions[0][0], sessions[-1][1])
    for i in range(0, 9001, 150):
        assert clock.position(clock.at(i)) == i


def test_inverse_does_not_double_count_when_axis_starts_between_sessions() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, dt("2026-11-26T15:00"), sessions[-1][1])
    assert clock.position(sessions[1][0]) == 0
    assert clock.at(0) == sessions[1][0]
    assert clock.position(clock.at(300)) == 300
    assert clock.at(clock.position(dt("2026-11-25T09:30"))) == dt("2026-11-25T09:30")
    assert clock.at(clock.position(dt("2026-11-30T09:15"))) == dt("2026-11-30T09:15")
    assert clock.at(-300) == dt("2026-11-25T09:55")
    assert clock.position(clock.at(-300)) == -300
    assert clock.at(-600) == dt("2026-11-25T09:50")
    assert clock.at(clock.position(dt("2026-11-25T09:00"))) == dt("2026-11-25T09:00")
    assert clock.at(-3600) == dt("2026-11-25T09:00")
    assert clock.at(clock.position(dt("2026-11-24T09:00"))) == dt("2026-11-24T09:00")
    assert clock.at(clock.position(dt("2026-12-01T09:00"))) == dt("2026-12-01T09:00")
    assert clock.at(3600) == dt("2026-11-30T09:00")
    assert clock.position(clock.at(3600)) == 3600
    assert clock.at(7200) == dt("2026-11-30T10:00")
    assert clock.at(-7200) == dt("2026-11-25T08:00")
    assert clock.position(clock.at(-7200)) == -7200
    assert clock.at(clock.position(dt("2026-11-25T10:00"))) == dt("2026-11-27T09:00")


def test_ticks_start_at_explicit_bound_after_earlier_closure() -> None:
    from zoneinfo import ZoneInfo

    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
    ]
    clock = TradingClock(sessions, dt("2026-11-27T09:30"), dt("2026-11-27T10:00"))
    coordinates, labels = clock.ticks(2, ZoneInfo("UTC"))
    assert coordinates[0] == 0
    assert labels[0] == "Nov 27 09:30"
    assert labels[1] == "Nov 27 10:00"


def test_inverse_from_later_session() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
        (dt("2026-11-30T09:00"), dt("2026-11-30T10:00")),
    ]
    clock = TradingClock(sessions, sessions[1][0], sessions[-1][1])
    for instant in [
        sessions[1][0],
        sessions[1][1],
        sessions[2][0],
        dt("2026-11-30T09:30"),
    ]:
        assert clock.at(clock.position(instant)) == (
            sessions[2][0] if instant == sessions[1][1] else instant
        )


@pytest.mark.parametrize(
    ("day", "hours"),
    [
        ("2026-11-25", ("14:30", "21:00")),  # ordinary day, winter time
        ("2026-07-06", ("13:30", "20:00")),  # ordinary day, summer time
        ("2026-11-26", None),  # Thanksgiving
        ("2026-11-27", ("14:30", "18:00")),  # half day
        ("2026-11-28", None),  # Saturday
        ("2025-01-09", None),  # one-off national day of mourning
    ],
)
def test_us_regular_sessions(day: str, hours: tuple[str, str] | None) -> None:
    from termseries.timeseries.trading import us_regular_sessions

    when = date.fromisoformat(day)
    expected = (
        [] if hours is None else [(dt(f"{day}T{hours[0]}"), dt(f"{day}T{hours[1]}"))]
    )
    assert us_regular_sessions(when, when) == expected


def test_calendar_catches_missing_historical_session_day() -> None:
    from termseries.timeseries.trading import validated_us_sessions

    partial = [
        (dt("2026-11-25T09:00"), dt("2026-11-26T01:00")),
        (dt("2026-11-30T09:00"), dt("2026-12-01T01:00")),
    ]
    with pytest.raises(ValueError, match="incomplete"):
        validated_us_sessions(partial)


def test_calendar_rejects_regular_early_close_mismatch() -> None:
    from termseries.timeseries.trading import validated_us_sessions

    wrong = [
        (dt("2026-11-25T09:00"), dt("2026-11-26T01:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-28T01:00")),
        (dt("2026-11-30T09:00"), dt("2026-12-01T01:00")),
    ]
    # The calendar agrees with early close at 18:00 UTC, but does not
    # independently prescribe extended-session endpoints.
    validated_us_sessions(wrong)


def test_calendar_rejects_missing_first_or_last_day_with_observation_bounds() -> None:
    from termseries.timeseries.trading import validated_us_sessions

    only_friday = [(dt("2026-11-27T09:00"), dt("2026-11-28T01:00"))]
    with pytest.raises(ValueError, match="incomplete"):
        validated_us_sessions(
            only_friday, dt("2026-11-25T10:00"), dt("2026-11-27T17:00")
        )


def test_calendar_rejects_regular_boundaries_not_just_missing_days() -> None:
    from termseries.timeseries.trading import validated_us_sessions

    with pytest.raises(ValueError, match="regular|mismatch"):
        validated_us_sessions(
            [(dt("2026-11-27T09:00"), dt("2026-11-27T17:00"))],
            dt("2026-11-27T14:30"),
            dt("2026-11-27T17:00"),
            [(dt("2026-11-27T14:30"), dt("2026-11-27T17:00"))],
        )


def test_calendar_validates_regular_early_close() -> None:
    from termseries.timeseries.trading import validated_us_sessions

    friday = [(dt("2026-11-27T09:00"), dt("2026-11-28T01:00"))]
    with pytest.raises(ValueError, match="regular|mismatch"):
        validated_us_sessions(
            friday,
            dt("2026-11-27T14:30"),
            dt("2026-11-27T18:00"),
            [(dt("2026-11-27T14:30"), dt("2026-11-27T21:00"))],
        )


def test_missing_schedule_day_cannot_be_mistaken_for_closed_market() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
    ]
    with pytest.raises(ValueError, match="closed"):
        clock_for_series({"A": [(dt("2026-11-26T15:00"), 1.0)]}, sessions)


def test_clock_rejects_mismatched_validated_exchange_sessions() -> None:
    from termseries.timeseries.trading import common_sessions

    first = yahoo_session_intervals(metadata(), extended=True)
    second = [(a, b) for a, b in first]
    second[1] = (second[1][0], second[1][1] + timedelta(hours=1))
    with pytest.raises(ValueError, match="schedule|calendar"):
        common_sessions({"A": first, "B": second})


def test_same_instant_across_sparse_series_and_nan_sentinel() -> None:
    clock = TradingClock(
        yahoo_session_intervals(metadata(), extended=True),
        dt("2026-11-25T09:00"),
        dt("2026-11-27T18:00"),
    )
    a = [(dt("2026-11-25T11:00"), 1.0), (dt("2026-11-27T10:00"), 2.0)]
    b = [(dt("2026-11-25T11:00"), 3.0), (dt("2026-11-25T12:00"), nan)]
    assert clock.position(a[0][0]) == clock.position(b[0][0])
    assert len(a) == 2 and len(b) == 2
    assert clock.position(b[1][0]) == 3 * 3600


def _chart(meta: dict, *stamps: str):
    from termseries.sources.yahoo import YahooChart

    return YahooChart([(dt(stamp), 1.0) for stamp in stamps], meta)


@pytest.mark.parametrize(
    "stamps",
    [
        # A single observed day, as with --last 1d.
        ("2026-11-27T10:00", "2026-11-27T16:00"),
        # Trimmed: Yahoo's covering range returns an earlier day too.
        ("2026-11-27T16:00",),
    ],
)
def test_fetch_validates_only_the_observed_days(monkeypatch, stamps) -> None:
    import termseries.sources.yahoo as yahoo_module

    monkeypatch.setattr(
        yahoo_module, "_fetch_chart", lambda *a, **k: _chart(metadata(), *stamps)
    )
    sessions: dict = {}
    yahoo_module.fetch_yahoo_series(
        ["AAPL"], "5d", "5m", include_pre_post=True, trading_sessions=sessions
    )
    assert sessions["AAPL"] == [(dt("2026-11-27T09:00"), dt("2026-11-28T01:00"))]


def test_tickers_with_different_observed_days_share_one_schedule(monkeypatch) -> None:
    import termseries.sources.yahoo as yahoo_module

    charts = {
        "A": _chart(metadata(), "2026-11-25T10:00", "2026-11-27T10:00"),
        "B": _chart(metadata(), "2026-11-25T10:00"),
    }
    monkeypatch.setattr(yahoo_module, "_fetch_chart", lambda t, *a, **k: charts[t])
    monkeypatch.setattr(yahoo_module.time, "sleep", lambda _: None)
    sessions: dict = {}
    yahoo_module.fetch_yahoo_series(["A", "B"], "5d", "5m", trading_sessions=sessions)
    assert sessions["A"] == sessions["B"]
    assert len(sessions["A"]) == 2


@pytest.mark.parametrize("trading", [False, True])
@pytest.mark.parametrize("extended", [False, True])
def test_extended_hours_are_requested_only_by_their_flag(
    monkeypatch, trading, extended
) -> None:
    import termseries.sources.yahoo as yahoo_module

    seen = []

    def fake(*args, include_pre_post, **kwargs):
        seen.append(include_pre_post)
        return _chart(metadata(), "2026-11-27T16:00")

    monkeypatch.setattr(yahoo_module, "_fetch_chart", fake)
    from typer.testing import CliRunner

    from termseries.cli.app import app

    flags = ["--extended-hours"] if extended else []
    if trading:
        flags += ["--time-axis", "trading"]
    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--output",
            "-",
            "yahoo",
            *flags,
            "--last",
            "1d",
            "--interval",
            "5m",
            "AAPL",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen == [extended]


def test_pane_chart_round_trips_the_trading_clock() -> None:
    from termseries.terminal.panes.chart import PaneChart

    clock = TradingClock(
        yahoo_session_intervals(metadata(), extended=True),
        dt("2026-11-25T10:00"),
        dt("2026-11-27T12:00"),
    )
    series = {"A": [(dt("2026-11-25T10:00"), 1.0), (dt("2026-11-27T10:00"), 2.0)]}
    chart = PaneChart(series, "5d", {"time_axis": "trading", "trading_clock": clock})
    restored = PaneChart.decode(chart.encode())
    other = restored.options["trading_clock"]
    stamp = dt("2026-11-27T10:00")
    assert other.position(stamp) == clock.position(stamp)
    assert restored.render(800, 300).startswith(b"\x89PNG")


def test_ticker_without_todays_session_shares_the_others_schedule(
    monkeypatch,
) -> None:
    """Before its first pre-market trade, Yahoo omits today for a ticker."""
    import termseries.sources.yahoo as yahoo_module

    behind = metadata()
    for name in ("pre", "regular", "post"):
        behind["tradingPeriods"][name] = behind["tradingPeriods"][name][:1]
    charts = {
        "A": _chart(metadata(), "2026-11-25T10:00", "2026-11-27T10:00"),
        "B": _chart(behind, "2026-11-25T10:00"),
    }
    monkeypatch.setattr(yahoo_module, "_fetch_chart", lambda t, *a, **k: charts[t])
    monkeypatch.setattr(yahoo_module.time, "sleep", lambda _: None)
    sessions: dict = {}
    yahoo_module.fetch_yahoo_series(["B", "A"], "5d", "5m", trading_sessions=sessions)
    assert sessions["A"] == sessions["B"]
    assert len(sessions["B"]) == 2


def test_tickers_disagreeing_on_a_day_are_rejected() -> None:
    from termseries.timeseries.trading import combine_sessions

    first = yahoo_session_intervals(metadata(), extended=True)
    second = [first[0], (first[1][0], first[1][1] - timedelta(hours=1))]
    with pytest.raises(ValueError, match="differ"):
        combine_sessions([first, second])


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--first", "5d"], "does not support --first"),
        (["--to", "2026-11-27"], "needs --from"),
    ],
)
def test_trading_axis_rejects_unbounded_ranges(
    options: list[str], message: str
) -> None:
    from typer.testing import CliRunner

    from termseries.cli.app import app

    result = CliRunner().invoke(
        app,
        ["--no-config", "yahoo", "--time-axis", "trading", "--interval", "5m"]
        + options
        + ["AAPL"],
    )
    assert result.exit_code != 0
    assert message in " ".join(result.output.replace("\u2502", " ").split())


def test_trading_axis_plots_a_past_date_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    import termseries.cli as cli
    import termseries.sources.yahoo as yahoo_module
    from termseries.cli.app import app

    # Yahoo appends today's quote, here on a day the schedule does not list.
    chart = _chart(
        metadata(), "2026-11-25T15:00", "2026-11-27T16:00", "2026-12-16T20:00"
    )
    monkeypatch.setattr(yahoo_module, "_fetch_chart", lambda *a, **k: chart)
    seen: dict = {}
    original = cli._render_png

    def inspect(*args, **kwargs):
        seen.update(kwargs, data=args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(cli, "_render_png", inspect)
    result = CliRunner().invoke(
        app,
        ["--no-config", "--output", str(tmp_path / "chart.png"), "yahoo"]
        + ["--time-axis", "trading", "--interval", "5m"]
        + ["--from", "2026-11-25", "--to", "2026-11-27", "AAPL"],
    )

    assert result.exit_code == 0, result.output
    assert [t for t, _ in seen["data"]["AAPL"]] == [
        dt("2026-11-25T15:00"),
        dt("2026-11-27T16:00"),
    ]
    # Midnight bounds must not widen the axis beyond the observations.
    assert "xlim" not in seen
    assert seen["trading_clock"].start == dt("2026-11-25T15:00")
    assert seen["trading_clock"].end == dt("2026-11-27T16:00")


@pytest.mark.parametrize(
    "gaps,breaks", [("connect", 0), ("show", 1), ("30m", 1), ("2h", 0)]
)
def test_gaps_are_measured_in_trading_time(gaps: str, breaks: int) -> None:
    from termseries.timeseries.gaps import apply_gaps

    clock = TradingClock(
        yahoo_session_intervals(metadata(), extended=True),
        dt("2026-11-25T09:00"),
        dt("2026-11-27T10:00"),
    )
    step = timedelta(minutes=5)
    # Bars run up to the close and resume at the next open: a night, not a gap.
    night = [dt("2026-11-26T01:00") - step * i for i in (3, 2, 1)]
    morning = [dt("2026-11-27T09:00") + step * i for i in (0, 1, 2)]
    # One hour without bars while the market was open.
    later = [morning[-1] + timedelta(hours=1)]
    series = {"A": [(stamp, 1.0) for stamp in night + morning + later]}
    result = apply_gaps(series, gaps, clock)["A"]
    sentinels = [stamp for stamp, value in result if value != value]
    assert len(sentinels) == breaks
    for stamp in sentinels:
        assert morning[-1] < stamp < later[0]
    assert [point for point in result if point[1] == point[1]] == series["A"]


def test_trading_axis_cli_accepts_gaps(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner

    import termseries.sources.yahoo as yahoo_module
    from termseries.cli.app import app

    stamps = ["2026-11-25T16:00", "2026-11-25T16:05", "2026-11-27T16:00"]
    monkeypatch.setattr(
        yahoo_module, "_fetch_chart", lambda *a, **k: _chart(metadata(), *stamps)
    )
    target = tmp_path / "gaps.png"
    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--gaps",
            "show",
            "--output",
            str(target),
            "yahoo",
            "--time-axis",
            "trading",
            "--last",
            "1mo",
            "--interval",
            "5m",
            "AAPL",
        ],
    )
    assert result.exit_code == 0, result.output
    assert target.exists()


def test_regular_hours_read_yahoos_list_shaped_schedule() -> None:
    meta = metadata()
    meta["tradingPeriods"] = meta["tradingPeriods"]["regular"]
    assert yahoo_session_intervals(meta) == [
        (dt("2026-11-25T14:30"), dt("2026-11-25T21:00")),
        (dt("2026-11-27T14:30"), dt("2026-11-27T18:00")),
    ]
    with pytest.raises(ValueError, match="session"):
        yahoo_session_intervals(meta, extended=True)


def test_chart_ending_at_a_close_is_not_labelled_as_the_next_open() -> None:
    sessions = [
        (dt("2026-11-25T09:00"), dt("2026-11-25T10:00")),
        (dt("2026-11-27T09:00"), dt("2026-11-27T10:00")),
    ]
    clock = TradingClock(sessions, sessions[0][0], sessions[0][1])
    assert clock.ticks(3, ZoneInfo("UTC"))[1][-1] == "Nov 25 10:00"


def test_extended_hours_need_intraday_data() -> None:
    from typer.testing import CliRunner

    from termseries.cli.app import app

    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--dry-run",
            "yahoo",
            "--extended-hours",
            "--last",
            "1y",
            "AAPL",
        ],
    )
    assert result.exit_code != 0
    assert "intraday" in result.output
