"""Tests for termseries.sources.polymarket module."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
import requests

from termseries.sources.polymarket import (
    _display_market_name,
    _fetch_price_history,
    _normalize_market_ref,
    _resolve_market_token,
    _search_market_payload,
    _slug_to_query,
    fetch_polymarket_series,
)


def _mock_resp(payload: object) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


def _recent_ts(hours_ago: float = 1) -> int:
    """Return a Unix epoch *hours_ago* hours before now (fresh, not fixed)."""
    dt = datetime.now(tz=timezone.utc) - timedelta(hours=hours_ago)
    return int(dt.timestamp())


class TestResolveMarketToken:
    def test_display_market_name_uses_party_from_question(self) -> None:
        payload = {
            "question": "Will Example Party win the most seats in the next election?"
        }
        assert _display_market_name(payload) == "Example Party"

    def test_normalizes_frontend_event_url(self) -> None:
        assert (
            _normalize_market_ref(
                "https://polymarket.com/event/fed-decision-in-october"
            )
            == "fed-decision-in-october"
        )

    def test_slug_to_query_removes_filler_words(self) -> None:
        assert _slug_to_query("will-bitcoin-hit-150k-in-2026") == "bitcoin 150k 2026"

    def test_resolves_yes_alias_to_first_token(self) -> None:
        payload = {
            "clobTokenIds": '["1001", "1002"]',
            "outcomes": '["Yes", "No"]',
        }
        with patch(
            "requests.get",
            return_value=_mock_resp(payload),
        ):
            label, token_id = _resolve_market_token("some-market", "yes")
        assert label == "Yes"
        assert token_id == "1001"

    def test_resolves_case_insensitive_outcome_label(self) -> None:
        payload = {
            "clobTokenIds": '["2001", "2002"]',
            "shortOutcomes": '["Trump", "Other"]',
        }
        with patch(
            "requests.get",
            return_value=_mock_resp(payload),
        ):
            label, token_id = _resolve_market_token("election-market", "trump")
        assert label == "Trump"
        assert token_id == "2001"

    def test_unknown_outcome_raises(self) -> None:
        payload = {
            "clobTokenIds": '["2001", "2002"]',
            "outcomes": '["Yes", "No"]',
        }
        with (
            patch(
                "requests.get",
                return_value=_mock_resp(payload),
            ),
            pytest.raises(ValueError, match="unknown outcome"),
        ):
            _resolve_market_token("some-market", "maybe")

    def test_falls_back_to_event_slug_when_market_slug_404s(self) -> None:
        event_payload = {
            "markets": [
                {
                    "clobTokenIds": '["3001", "3002"]',
                    "outcomes": '["Yes", "No"]',
                }
            ]
        }
        with patch(
            "termseries.sources.polymarket._get_json",
            side_effect=[RuntimeError("404 Client Error"), event_payload],
        ):
            label, token_id = _resolve_market_token("event-slug", "yes")
        assert label == "Yes"
        assert token_id == "3001"


class TestSearchMarketPayload:
    def test_prefers_best_matching_open_market(self) -> None:
        payload = {
            "events": [
                {
                    "markets": [
                        {
                            "slug": "will-bitcoin-hit-150k-by-june-30-2026",
                            "question": "Will Bitcoin hit $150k by June 30, 2026?",
                            "active": True,
                            "closed": False,
                            "endDate": "2026-06-30T04:00:00Z",
                            "clobTokenIds": '["1", "2"]',
                            "outcomes": '["Yes", "No"]',
                        },
                        {
                            "slug": "will-bitcoin-hit-150k-by-december-31-2026",
                            "question": "Will Bitcoin hit $150k by December 31, 2026?",
                            "active": True,
                            "closed": False,
                            "endDate": "2026-12-31T05:00:00Z",
                            "clobTokenIds": '["3", "4"]',
                            "outcomes": '["Yes", "No"]',
                        },
                    ]
                }
            ]
        }
        with patch("termseries.sources.polymarket._get_json", return_value=payload):
            market = _search_market_payload("will-bitcoin-hit-150k-in-2026")
        assert market["slug"] == "will-bitcoin-hit-150k-by-december-31-2026"

    def test_resolve_market_token_falls_back_to_search(self) -> None:
        search_payload = {
            "events": [
                {
                    "markets": [
                        {
                            "slug": "will-bitcoin-hit-150k-by-december-31-2026",
                            "question": "Will Bitcoin hit $150k by December 31, 2026?",
                            "active": True,
                            "closed": False,
                            "endDate": "2026-12-31T05:00:00Z",
                            "clobTokenIds": '["3", "4"]',
                            "outcomes": '["Yes", "No"]',
                        }
                    ]
                }
            ]
        }
        with patch(
            "termseries.sources.polymarket._get_json",
            side_effect=[
                RuntimeError("404 Client Error"),
                RuntimeError("404 Client Error"),
                search_payload,
            ],
        ):
            label, token_id = _resolve_market_token(
                "will-bitcoin-hit-150k-in-2026", "yes"
            )
        assert label == "Yes"
        assert token_id == "3"


class TestFetchPriceHistory:
    def test_weekly_history_uses_five_minute_buckets_and_follows_cursor(self) -> None:
        first = {
            "data": [{"timestamp": 1000, "price": 0.4}],
            "pagination": {"has_more": True, "next_cursor": "next"},
        }
        last = {"data": [{"timestamp": 1300, "price": 0.5}]}
        with patch(
            "requests.get",
            side_effect=[_mock_resp(first), _mock_resp(last)],
        ) as get:
            points = _fetch_price_history("1001", interval="1w", fidelity=1)
        assert [price for _, price in points] == [0.4, 0.5]
        params = get.call_args_list[0].kwargs["params"]
        assert params["bucketSeconds"] == 300
        assert get.call_args.kwargs["params"] == {**params, "cursor": "next"}

    def test_parses_history_points_as_utc(self) -> None:
        payload = {"data": [{"timestamp": 1_700_000_000, "price": 0.44}]}
        with patch(
            "requests.get",
            return_value=_mock_resp(payload),
        ):
            pts = _fetch_price_history("1001", interval="1h", fidelity=5)
        assert pts == [(datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc), 0.44)]

    def test_empty_history_raises(self) -> None:
        with (
            patch(
                "requests.get",
                return_value=_mock_resp({"data": []}),
            ),
            pytest.raises(RuntimeError, match="no price history"),
        ):
            _fetch_price_history("1001", interval="1h", fidelity=1)


class TestFetchPolymarketSeries:
    def test_fetches_market_series_and_deduplicates_slugs(self) -> None:
        market_payload = {
            "clobTokenIds": '["1001", "1002"]',
            "outcomes": '["Yes", "No"]',
        }
        history_payload = {"data": [{"timestamp": _recent_ts(1), "price": 0.61}]}

        with patch(
            "requests.get",
            side_effect=[_mock_resp(market_payload), _mock_resp(history_payload)],
        ) as mock_get:
            data = fetch_polymarket_series(
                ["btc-150k", "btc-150k"],
                "7d",
                outcome="yes",
                interval="1h",
                fidelity=3,
            )

        assert list(data) == ["Polymarket: Yes"]
        assert data["Polymarket: Yes"][0][1] == 0.61
        assert mock_get.call_count == 2
        history_call = mock_get.call_args_list[1]
        assert (
            history_call.args[0] == "https://data-api.polymarket.com/v2/prices-history"
        )
        assert history_call.kwargs["params"]["tokenId"] == "1001"
        assert history_call.kwargs["params"]["interval"] == "1h"
        assert history_call.kwargs["params"]["bucketSeconds"] == 180
        assert "startTs" not in history_call.kwargs["params"]
        assert "endTs" not in history_call.kwargs["params"]

    def test_max_period_omits_time_bounds_and_uses_max_interval(self) -> None:
        market_payload = {
            "clobTokenIds": '["1001", "1002"]',
            "outcomes": '["Yes", "No"]',
        }
        history_payload = {"data": [{"timestamp": 1_700_000_000, "price": 0.61}]}

        with patch(
            "requests.get",
            side_effect=[_mock_resp(market_payload), _mock_resp(history_payload)],
        ) as mock_get:
            fetch_polymarket_series(["btc-150k"], "max")

        params = mock_get.call_args_list[1].kwargs["params"]
        assert params["interval"] == "max"
        assert "bucketSeconds" not in params
        assert "startTs" not in params
        assert "endTs" not in params

    def test_non_native_period_fetches_covering_window_and_trims(self) -> None:
        market_payload = {
            "clobTokenIds": '["1001", "1002"]',
            "outcomes": '["Yes", "No"]',
        }
        history_payload = {
            "data": [
                {"timestamp": _recent_ts(200), "price": 0.10},
                {"timestamp": _recent_ts(1), "price": 0.20},
            ]
        }

        with patch(
            "requests.get",
            side_effect=[_mock_resp(market_payload), _mock_resp(history_payload)],
        ) as mock_get:
            data = fetch_polymarket_series(["btc-150k"], "30d")

        assert mock_get.call_args_list[1].kwargs["params"]["interval"] == "max"
        assert len(data["Polymarket: Yes"]) <= 2

    def test_empty_markets_raise(self) -> None:
        with pytest.raises(ValueError, match="No Polymarket market slugs"):
            fetch_polymarket_series([], "7d")

    def test_event_slug_expands_to_multiple_market_series(self) -> None:
        event_payload = {
            "markets": [
                {
                    "slug": "candidate-a",
                    "clobTokenIds": '["1001", "1002"]',
                    "outcomes": '["Yes", "No"]',
                },
                {
                    "slug": "candidate-b",
                    "clobTokenIds": '["2001", "2002"]',
                    "outcomes": '["Yes", "No"]',
                },
            ]
        }
        history_a = {"data": [{"timestamp": _recent_ts(1), "price": 0.61}]}
        history_b = {"data": [{"timestamp": _recent_ts(1), "price": 0.24}]}

        with patch(
            "termseries.sources.polymarket._get_json",
            side_effect=[
                RuntimeError("404 Client Error"),
                event_payload,
                history_a,
                history_b,
            ],
        ):
            data = fetch_polymarket_series(["winner-event"], "30d")

        assert list(data) == ["candidate-a: Yes", "candidate-b: Yes"]

    def test_multiple_markets_share_the_same_trim_reference(self) -> None:
        """Two markets trimmed in one call must share one reference time,
        not each anchor to their own last data point (which could differ)."""
        event_payload = {
            "markets": [
                {
                    "slug": "candidate-a",
                    "clobTokenIds": '["1001", "1002"]',
                    "outcomes": '["Yes", "No"]',
                },
                {
                    "slug": "candidate-b",
                    "clobTokenIds": '["2001", "2002"]',
                    "outcomes": '["Yes", "No"]',
                },
            ]
        }
        history_a = {"data": [{"timestamp": _recent_ts(1), "price": 0.61}]}
        history_b = {"data": [{"timestamp": _recent_ts(1), "price": 0.24}]}

        with (
            patch(
                "termseries.sources.polymarket._get_json",
                side_effect=[
                    RuntimeError("404 Client Error"),
                    event_payload,
                    history_a,
                    history_b,
                ],
            ),
            patch(
                "termseries.sources.polymarket.filter_period",
                wraps=lambda pts, *a, **kw: pts,
            ) as mock_filter,
        ):
            fetch_polymarket_series(["winner-event"], "30d")

        assert mock_filter.call_count == 2
        references = {call.kwargs["reference"] for call in mock_filter.call_args_list}
        assert len(references) == 1
        assert next(iter(references)) is not None

    def test_tz_is_resolved_and_threaded_to_filter_period(self) -> None:
        market_payload = {
            "clobTokenIds": '["1001", "1002"]',
            "outcomes": '["Yes", "No"]',
        }
        history_payload = {"data": [{"timestamp": _recent_ts(1), "price": 0.61}]}

        with (
            patch(
                "requests.get",
                side_effect=[_mock_resp(market_payload), _mock_resp(history_payload)],
            ),
            patch(
                "termseries.sources.polymarket.filter_period",
                wraps=lambda pts, *a, **kw: pts,
            ) as mock_filter,
        ):
            fetch_polymarket_series(["btc-150k"], "30d", tz="America/Los_Angeles")

        assert str(mock_filter.call_args.kwargs["tz"]) == "America/Los_Angeles"

    def test_skips_markets_with_no_history_if_others_have_data(self) -> None:
        event_payload = {
            "markets": [
                {
                    "slug": "candidate-a",
                    "clobTokenIds": '["1001", "1002"]',
                    "outcomes": '["Yes", "No"]',
                },
                {
                    "slug": "candidate-b",
                    "clobTokenIds": '["2001", "2002"]',
                    "outcomes": '["Yes", "No"]',
                },
            ]
        }
        history_a = {"data": [{"timestamp": _recent_ts(1), "price": 0.61}]}
        empty_history: dict[str, list[object]] = {"data": []}

        with patch(
            "termseries.sources.polymarket._get_json",
            side_effect=[
                RuntimeError("404 Client Error"),
                event_payload,
                history_a,
                empty_history,
            ],
        ):
            data = fetch_polymarket_series(["winner-event"], "30d")

        assert list(data) == ["candidate-a: Yes"]


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ([], "unexpected Polymarket market"),
        ({}, "was missing"),
        ({"clobTokenIds": "["}, "not valid JSON"),
        ({"clobTokenIds": "{}"}, "not a list"),
        ({"clobTokenIds": [" "]}, "was empty"),
        ({"clobTokenIds": ["1"], "outcomes": ["Yes", "No"]}, "length mismatch"),
    ],
)
def test_bad_market_metadata(payload, error):
    with (
        patch("requests.get", return_value=_mock_resp(payload)),
        pytest.raises(RuntimeError, match=error),
    ):
        _resolve_market_token("market", "yes")


def test_outcome_label_takes_precedence_over_alias():
    payload = {"clobTokenIds": ["a", "b"], "outcomes": ["No", "Yes"]}
    with patch("requests.get", return_value=_mock_resp(payload)):
        assert _resolve_market_token("market", " YES ") == ("Yes", "b")
        assert _resolve_market_token("market", "y") == ("No", "a")
        with pytest.raises(ValueError, match="cannot be empty"):
            _resolve_market_token("market", " ")


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        (None, "unexpected Polymarket event"),
        ({"markets": []}, "event has no markets"),
        ({"markets": [None]}, "no usable market"),
        ({"markets": [{}, {}]}, "resolved to 2 markets"),
    ],
)
def test_bad_event_metadata(payload, error):
    with (
        patch(
            "termseries.sources.polymarket._get_json",
            side_effect=[RuntimeError("404"), payload],
        ),
        pytest.raises(RuntimeError, match=error),
    ):
        _resolve_market_token("event", "yes")


@pytest.mark.parametrize(
    "reply", [[], {"events": [None, {"markets": "bad"}, {"markets": [None]}]}]
)
def test_search_rejects_unusable_results(reply):
    with (
        patch("requests.get", return_value=_mock_resp(reply)),
        pytest.raises(
            RuntimeError,
            match="unexpected Polymarket search|no Polymarket market matched",
        ),
    ):
        _search_market_payload("event")


@pytest.mark.parametrize(
    "failures", [[RuntimeError("503")], [RuntimeError("404"), RuntimeError("503")]]
)
def test_lookup_does_not_fall_back_on_server_failure(failures):
    with (
        patch(
            "termseries.sources.polymarket._get_json", side_effect=failures
        ) as request,
        pytest.raises(RuntimeError, match="503"),
    ):
        _resolve_market_token("event", "yes")
    assert request.call_count == len(failures)


@pytest.mark.parametrize("cursor", [None, "", 42, "same"])
def test_missing_or_repeated_history_cursor_stops_pagination(cursor):
    page = {"data": [], "pagination": {"has_more": True, "next_cursor": cursor}}
    with (
        patch(
            "requests.get", side_effect=[_mock_resp(page), _mock_resp(page)]
        ) as request,
        pytest.raises(RuntimeError, match="invalid Polymarket history cursor"),
    ):
        _fetch_price_history("token", interval="1d", fidelity=1)
    assert request.call_count == (2 if cursor == "same" else 1)


@pytest.mark.parametrize(
    ("history", "error"),
    [
        ({"data": {}}, "unexpected Polymarket history"),
        (
            {"data": [None, {"timestamp": 5}, {"price": 0.4}]},
            "no valid Polymarket price points",
        ),
        ({"data": []}, "No Polymarket price history"),
        ({"data": [{"timestamp": 1, "price": 0.1}]}, "No Polymarket price history"),
    ],
)
def test_no_usable_history(history, error):
    payload = {"clobTokenIds": ["a"], "outcomes": ["Yes"]}
    with (
        patch("requests.get", side_effect=[_mock_resp(payload), _mock_resp(history)]),
        pytest.raises(RuntimeError, match=error),
    ):
        fetch_polymarket_series(["market"], "2d")


@pytest.mark.parametrize(
    ("payload", "label"),
    [
        ({"question": "Which team?"}, "Which team"),
        ({"slug": "will-uk-green-party-win-election"}, "UK Green Party"),
        ({}, "Polymarket"),
    ],
)
def test_market_label_fallback(payload, label):
    assert _display_market_name(payload) == label


@pytest.mark.parametrize(
    ("period", "auto", "covering"),
    [
        ("6h", "1m", "6h"),
        ("7h", "1h", "1d"),
        ("3d", "1h", "1w"),
        ("4d", "6h", "1w"),
        ("30d", "6h", "max"),
        ("31d", "1d", "max"),
        ("180d", "1d", "max"),
        ("181d", "1w", "max"),
        ("max", "max", "max"),
    ],
)
def test_provider_interval_boundaries(period, auto, covering):
    from termseries.sources.polymarket import (
        polymarket_auto_interval,
        polymarket_covering_range,
    )

    assert polymarket_auto_interval(period) == auto
    assert polymarket_covering_range(period) == covering


def test_transport_error_identifies_failing_market():
    with (
        patch("requests.get", side_effect=requests.Timeout("too slow")) as get,
        pytest.raises(
            RuntimeError, match="Polymarket request failed.*market-x.*too slow"
        ),
    ):
        fetch_polymarket_series(["market-x"], "7d")
    get.assert_called_once()
