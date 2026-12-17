"""Cross-series rankings and shared colored segments."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from termseries.chart.modes.rank import rank_series

T = datetime(2024, 1, 1, tzinfo=timezone.utc)


def data():
    return {
        name: [(T + timedelta(days=i), v) for i, v in enumerate(values)]
        for name, values in {
            "A": [3.0, 2.0, 1.0],
            "B": [3.0, 1.0, 2.0],
            "C": [1.0, 2.0, 3.0],
        }.items()
    }


def test_competition_ranks_and_swaps():
    ranked = rank_series(data())
    assert ranked["A"][2] == [1.0, 1.0, 3.0]
    assert ranked["B"][2] == [1.0, 3.0, 2.0]
    assert ranked["C"][2] == [3.0, 1.0, 1.0]
    assert ranked["A"][1][0] == ranked["B"][1][0]
    assert (ranked["A"][1][0] + ranked["B"][1][0]) / 2 == 1.0


def test_all_tied_exact_ranks():
    ranked = rank_series({n: [(T, 1.0)] for n in ("A", "B", "C")})
    assert [r[2][0] for r in ranked.values()] == [1.0, 1.0, 1.0]
    assert {r[1][0] for r in ranked.values()} == {1.0}
    assert all(abs(r[1][0] - 1) <= 0.181 for r in ranked.values())


def test_missing_not_forward_filled():
    ranked = rank_series(
        {
            "A": [(T, 1.0), (T + timedelta(days=1), math.nan)],
            "B": [(T, 2.0), (T + timedelta(days=1), 1.0)],
        }
    )
    assert math.isnan(ranked["A"][1][1])
    assert ranked["B"][2][1] == 1.0


def test_no_overlap_and_single_series():
    with pytest.raises(ValueError, match="two series"):
        rank_series({"A": [(T, 1.0)]})
    with pytest.raises(ValueError, match="overlapping"):
        rank_series({"A": [(T, 1.0)], "B": []})


def test_renderers():
    from termseries.browser import build_figure
    from termseries.render import _render_png

    assert _render_png(data(), (4, 2), "3d", mode="rank").startswith(b"\x89PNG")
    pytest.importorskip("plotly")
    fig = build_figure(data(), (4, 2), "3d", mode="rank")
    assert fig.data[0].line.shape == "hv"
    assert list(fig.data[0].customdata) == [1.0, 1.0, 3.0]
    assert fig.data[0].y[0] == fig.data[2].y[0]
    assert fig.layout.yaxis.range[0] > fig.layout.yaxis.range[1]


def test_cli_rank_mode(monkeypatch):
    from unittest.mock import Mock

    from typer.testing import CliRunner

    import termseries.cli as cli

    render = Mock(return_value=b"png")
    monkeypatch.setattr(cli, "fetch_yahoo_series", lambda *a, **kw: data())
    monkeypatch.setattr(cli, "_render_png", render)
    monkeypatch.setattr(cli, "_output_png", Mock())
    result = CliRunner().invoke(cli.app, ["--mode", "rank", "yahoo", "A", "B", "C"])
    assert result.exit_code == 0, result.output
    assert render.call_args.kwargs["mode"] == "rank"


def test_shared_segments_alternate_without_offsets():
    from termseries.chart.modes.rank import rank_segments

    ranked = rank_series(
        {n: [(T, 1.0), (T + timedelta(days=1), 1.0)] for n in ("A", "B", "C")}
    )
    segments = rank_segments(ranked)
    assert all(len(parts) == 6 for parts in segments.values())
    pieces = sorted(
        (start, end, name)
        for name, parts in segments.items()
        for start, low, end, high in parts
    )
    assert [name for _, _, name in pieces] == ["A", "B", "C"] * 6
    assert pieces[0][0] == T
    assert pieces[-1][1] == T + timedelta(days=1)
    assert all(a[1] == b[0] for a, b in zip(pieces, pieces[1:], strict=False))
    assert all(
        low == high == 1.0 for parts in segments.values() for _, low, _, high in parts
    )


@pytest.mark.parametrize(
    "style,expected",
    [("linear", 1), ("step-pre", 7), ("step-post", 7), ("step-mid", 8)],
)
def test_line_style_geometry(style, expected):
    from termseries.chart.modes.rank import rank_segments

    ranked = rank_series(
        {
            "A": [(T, 2.0), (T + timedelta(days=1), 1.0)],
            "B": [(T, 1.0), (T + timedelta(days=1), 2.0)],
        }
    )
    parts = rank_segments(ranked, style)["A"]
    assert len(parts) == expected
    if style == "linear":
        assert parts == [(T, 1.0, T + timedelta(days=1), 2.0)]
    else:
        assert all(start == end or low == high for start, low, end, high in parts)


@pytest.mark.parametrize("count", [2, 3, 5])
def test_curved_ties_meet_at_points_and_fan_apart(count):
    from termseries.chart.modes.rank import rank_segments

    ranked = rank_series(
        {str(i): [(T, 1.0), (T + timedelta(days=1), 1.0)] for i in range(count)}
    )
    paths = rank_segments(ranked, ties="curved")
    middles = []
    for parts in paths.values():
        assert parts[0][:2] == (T, 1.0)
        assert parts[-1][2:] == (T + timedelta(days=1), 1.0)
        middles.append(parts[11][3])
    assert len(set(middles)) == count
    assert max(middles) - min(middles) == pytest.approx(0.24)


def test_curved_renderer():
    from termseries.render import _render_png

    assert _render_png(
        data(), (4, 2), "3d", mode="rank", rank_ties="curved"
    ).startswith(b"\x89PNG")


@pytest.mark.parametrize("position", ["top", "bottom"])
def test_rank_axis_orientation(position):
    from termseries.browser import build_figure
    from termseries.render import _render_png

    assert _render_png(data(), (4, 2), "3d", mode="rank", rank_one=position).startswith(
        b"\x89PNG"
    )
    pytest.importorskip("plotly")
    fig = build_figure(data(), (4, 2), "3d", mode="rank", rank_one=position)
    lower, upper = fig.layout.yaxis.range
    assert (lower > upper) == (position == "top")
    assert list(fig.data[0].customdata) == [1.0, 1.0, 3.0]


@pytest.mark.parametrize(
    "args", [["--rank-one", "bottom"], ["--mode", "rank", "--rank-one", "sideways"]]
)
def test_invalid_rank_one_cli(args):
    from typer.testing import CliRunner

    from termseries.cli import app

    assert CliRunner().invoke(app, [*args, "yahoo", "A", "B"]).exit_code != 0


@pytest.mark.parametrize("style", ["step-pre", "step-post", "step-mid"])
def test_curved_vertical_transitions(style):
    from termseries.chart.modes.rank import rank_segments

    ranked = rank_series(
        {
            "A": [(T, 2.0), (T + timedelta(days=1), 1.0)],
            "B": [(T, 1.0), (T + timedelta(days=1), 2.0)],
        }
    )
    paths = rank_segments(ranked, style, "curved")
    transition = {
        "step-pre": T,
        "step-post": T + timedelta(days=1),
        "step-mid": T + timedelta(hours=12),
    }[style]
    for parts in paths.values():
        curved = [p for p in parts if p[1] != p[3]]
        assert len(curved) == 24
        assert curved[0][:2] == (transition, 1.0)
        assert curved[-1][2:] == (transition, 2.0)
        assert any(start != transition for start, _, _, _ in curved)
        assert all(math.isfinite(y) for _, low, _, high in curved for y in (low, high))


def test_curve_hover_does_not_claim_fractional_rank():
    pytest.importorskip("plotly")
    from termseries.browser import build_figure

    fig = build_figure(data(), (4, 2), "3d", mode="rank", rank_ties="curved")
    for trace in fig.data:
        if trace.mode == "lines":
            assert "%{y}" not in trace.hovertemplate
            assert "Connection between observations" in trace.hovertemplate
        else:
            assert "Rank %{customdata}" in trace.hovertemplate
    assert fig.layout.hovermode == "x unified"


@pytest.mark.parametrize("ties", ["dashed", "curved"])
def test_partial_vertical_overlap_preserves_both_owners(ties):
    from termseries.chart.modes.rank import rank_segments

    end = T + timedelta(days=1)
    ranked = {
        "A": ([T, end], [1.0, 4.0], [1.0, 4.0]),
        "B": ([T, end], [2.0, 3.0], [2.0, 3.0]),
    }
    paths = rank_segments(ranked, "step-post", ties)
    for name in ("A", "B"):
        shared = [
            part
            for part in paths[name]
            if 2 <= part[1] <= 3 and 2 <= part[3] <= 3 and part[1] != part[3]
        ]
        assert len(shared) == (6 if ties == "dashed" else 24)
        if ties == "curved":
            assert shared[0][:2] == (end, 2.0)
            assert shared[-1][2:] == (end, 3.0)
    if ties == "dashed":
        a = {(p[1], p[3]) for p in paths["A"] if p[0] == p[2]}
        b = {(p[1], p[3]) for p in paths["B"] if p[0] == p[2]}
        assert not a.intersection(b)
