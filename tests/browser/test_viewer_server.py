"""Loopback viewer ticker reloads without external network access."""

from threading import Thread
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from typer.testing import CliRunner

from termseries.browser.server import make_server
from termseries.cli import app
from tests.browser.support import needs_plotly


def test_reload_symbols_and_bad_input():
    render = Mock(return_value="<html>new chart</html>")
    with make_server(render, ["MSFT", "AAPL"]) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}/"
        try:
            assert (
                urlopen(url + "chart?symbols=nvda,tsla").read()
                == b"<html>new chart</html>"
            )
            render.assert_called_with(["NVDA", "TSLA"])
            urlopen(url + "chart?symbols=msft%20aapl").read()
            render.assert_called_with(["MSFT", "AAPL"])
            with pytest.raises(HTTPError) as error:
                urlopen(url + "chart?symbols=%3Cscript%3E")
            assert error.value.code == 400
            with pytest.raises(HTTPError) as error:
                urlopen(url + "other")
            assert error.value.code == 404
            render.side_effect = RuntimeError("<bad ticker>")
            with pytest.raises(HTTPError) as error:
                urlopen(url + "chart")
            assert b"&lt;bad ticker&gt;" in error.value.read()
        finally:
            server.shutdown()
            thread.join()


@needs_plotly
def test_server_cli_uses_requested_symbols(monkeypatch):
    import termseries.browser as browser
    import termseries.browser.server as server_module
    import termseries.cli as cli
    from tests.chart.modes.test_aligned import DATA

    fetch = Mock(return_value=DATA)
    render = Mock(return_value="<html></html>")
    monkeypatch.setattr(cli, "fetch_yahoo_series", fetch)
    monkeypatch.setattr(browser, "render_html", render)

    def serve(callback, symbols, open_browser, **options):
        assert symbols == ["MSFT", "AAPL"]
        callback(["NVDA", "TSLA"])
        pytest.importorskip("plotly")
        options["view"](["NVDA", "TSLA"], {"mode": "absolute", "included": ["A", "B"]})
        assert fetch.call_count == 1
        with pytest.raises(ValueError, match="at least one"):
            options["view"](["NVDA", "TSLA"], {"included": []})

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    result = CliRunner().invoke(
        app, ["--backend", "plotly", "--serve", "yahoo", "MSFT", "AAPL", "--last", "2y"]
    )
    assert result.exit_code == 0, result.output
    assert fetch.call_args.args[0] == ["NVDA", "TSLA"]
    assert render.call_args.kwargs["live"] is True


def test_loading_shell_does_not_wait_for_yahoo():
    render = Mock(side_effect=AssertionError("Root must not fetch data"))
    with make_server(render, ["MSFT"]) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            response = urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=2)
            assert b"Loading source data" in response.read()
            render.assert_not_called()
        finally:
            server.shutdown()
            thread.join()


def test_fixed_port_and_json_view_endpoint():
    import json
    from urllib.parse import urlencode

    view = Mock(return_value={"data": [], "layout": {}})
    with make_server(Mock(), ["A", "B"], view=view) as server:
        port = server.server_port
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            query = urlencode(
                {
                    "symbols": "A B",
                    "state": json.dumps({"mode": "rank", "included": ["A", "B"]}),
                }
            )
            response = urlopen(f"http://127.0.0.1:{port}/view?{query}")
            assert response.headers["Content-Type"] == "application/json"
            assert json.loads(response.read()) == {"data": [], "layout": {}}
            view.assert_called_once_with(
                ["A", "B"], {"mode": "rank", "included": ["A", "B"]}
            )
            with pytest.raises(OSError):
                make_server(Mock(), ["A"], port=port)
        finally:
            server.shutdown()
            thread.join()
    with make_server(Mock(), ["A"], port=port) as restarted:
        assert restarted.server_port == port


def test_port_requires_server():
    result = CliRunner().invoke(app, ["--port", "8765", "yahoo", "A"])
    assert result.exit_code != 0
    assert "--port requires --serve" in result.output


@pytest.mark.parametrize(
    "source,inputs",
    [
        ("csv", ["/tmp/My Readings.csv:temp,humidity"]),
        ("obsidian", ["/tmp/My Vault/Daily:mood,weight"]),
        ("hass", ["sensor.LivingRoom", "sensor.temperature"]),
        ("polymarket", ["https://polymarket.com/event/My-Market", "123456789"]),
    ],
)
def test_generic_source_inputs_preserved(source, inputs):
    import json
    import shlex
    from urllib.parse import urlencode

    render = Mock(return_value="<html>source</html>")
    view = Mock(return_value={"data": [], "layout": {}})
    with make_server(render, inputs, source=source, view=view) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/"
        try:
            query = urlencode({"inputs": shlex.join(inputs)})
            assert urlopen(base + "chart?" + query).status == 200
            render.assert_called_once_with(inputs)
            query = urlencode({"items": json.dumps(inputs), "state": "{}"})
            assert urlopen(base + "view?" + query).status == 200
            view.assert_called_once_with(inputs, {})
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    "source,fetch_name,inputs",
    [
        ("csv", "fetch_csv_series", ["My Readings.csv:a,b"]),
        ("obsidian", "fetch_obsidian_series", ["My Vault/Daily:mood,weight"]),
        ("hass", "fetch_hass_series", ["sensor.temperature"]),
        ("polymarket", "fetch_polymarket_series", ["market-slug"]),
    ],
)
@needs_plotly
def test_cli_generic_server_uses_source_adapter(
    monkeypatch, source, fetch_name, inputs
):
    import termseries.browser as browser
    import termseries.browser.server as server_module
    import termseries.cli as cli
    from tests.chart.modes.test_aligned import DATA

    fetch = Mock(return_value=DATA)
    render = Mock(return_value="<html></html>")
    monkeypatch.setattr(cli, fetch_name, fetch)
    monkeypatch.setattr(browser, "render_html", render)
    monkeypatch.setattr(cli, "expand_entities", lambda entities: entities)
    monkeypatch.setattr(cli, "_detect_unit", lambda entity: "value")

    def serve(callback, requested, open_browser, **options):
        assert options["source"] == source
        assert requested == inputs
        callback(inputs)

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    result = CliRunner().invoke(
        app, ["--backend", "plotly", "--serve", source, *inputs]
    )
    assert result.exit_code == 0, result.output
    assert fetch.call_args.args[0] == inputs
    assert render.call_args.kwargs["source_inputs"] == inputs
    assert render.call_args.kwargs["source"] == source


@needs_plotly
def test_live_snapshots_refresh_atomically_and_keep_old_views_consistent(monkeypatch):
    from datetime import datetime, timezone

    import termseries.browser as browser
    import termseries.browser.server as server_module
    import termseries.cli as cli

    fetch = Mock(
        side_effect=lambda names, *a, **kw: {
            name: [(datetime(2024, 1, 1, tzinfo=timezone.utc), float(fetch.call_count))]
            for name in names
        }
    )
    render = Mock(return_value="<html></html>")
    monkeypatch.setattr(cli, "fetch_yahoo_series", fetch)
    monkeypatch.setattr(browser, "render_html", render)

    def serve(callback, inputs, open_browser, **options):
        callback(inputs)
        old = render.call_args.kwargs["snapshot"]
        old_state = {"mode": "absolute", "snapshot": old}
        assert options["view"](inputs, old_state)["data"][0]["y"] == [1.0]
        options["refresh"](inputs)
        new = render.call_args.kwargs["snapshot"]
        assert new != old
        assert options["view"](inputs, {"mode": "absolute", "snapshot": new})["data"][
            0
        ]["y"] == [2.0]
        assert options["view"](inputs, old_state)["data"][0]["y"] == [1.0]
        assert fetch.call_count == 2
        for i in range(8):
            callback(["X" + str(i)])
        with pytest.raises(ValueError, match="snapshot has expired"):
            options["view"](inputs, old_state)

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    result = CliRunner().invoke(app, ["--backend", "plotly", "--serve", "yahoo", "A"])
    assert result.exit_code == 0, result.exception


@pytest.mark.parametrize("override", [False, True])
@needs_plotly
def test_live_hass_units_follow_selected_sensors(monkeypatch, override):
    from datetime import datetime, timezone

    import termseries.browser as browser
    import termseries.browser.server as server_module
    import termseries.cli as cli

    units = {"sensor.temperature": "°C", "sensor.power": "W"}
    monkeypatch.setattr(cli, "expand_entities", lambda names: names)
    detect = Mock(side_effect=units.__getitem__)
    monkeypatch.setattr(cli, "_detect_unit", detect)
    monkeypatch.setattr(
        cli,
        "fetch_hass_series",
        lambda names, *a, **kw: {
            name: [(datetime(2024, 1, 1, tzinfo=timezone.utc), 1.0)] for name in names
        },
    )
    render = Mock(return_value="<html></html>")
    monkeypatch.setattr(browser, "render_html", render)

    def serve(callback, inputs, open_browser, **options):
        callback(["sensor.temperature"])
        assert render.call_args.kwargs["value_unit"] == ("custom" if override else "°C")
        callback(["sensor.power"])
        assert render.call_args.kwargs["value_unit"] == ("custom" if override else "W")
        if override:
            callback(list(units))
            assert render.call_args.kwargs["value_unit"] == "custom"
            detect.assert_not_called()
        else:
            with pytest.raises(ValueError, match="Incompatible sensor units"):
                callback(list(units))
        units["sensor.power"] = "kW"
        options["refresh"](["sensor.power"])
        assert render.call_args.kwargs["value_unit"] == ("custom" if override else "kW")

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    args = ["--backend", "plotly", "--serve", "hass", "sensor.temperature"]
    if override:
        args += ["--unit", "custom"]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.exception


def test_server_wildcard_host():
    with make_server(Mock(return_value="chart"), ["A"], host="0.0.0.0") as server:
        assert server.server_address[0] == "0.0.0.0"


def test_cli_host_requires_serve():
    result = CliRunner().invoke(app, ["--host", "0.0.0.0", "yahoo", "AAPL"])
    assert result.exit_code != 0
    assert "--host requires --serve" in result.output


@pytest.mark.parametrize("host", [None, "0.0.0.0"])
@needs_plotly
def test_cli_passes_bind_host(monkeypatch, host):
    import termseries.browser.server as server_module

    serve = Mock()
    monkeypatch.setattr(server_module, "serve_viewer", serve)
    args = ["--backend", "plotly", "--serve"]
    if host:
        args += ["--host", host]
    result = CliRunner().invoke(app, args + ["yahoo", "BTC-USD"])
    assert result.exit_code == 0, result.output
    assert serve.call_args.kwargs["host"] == (host or "127.0.0.1")


@needs_plotly
def test_live_viewer_reuses_tickers_but_refresh_fetches_full_set(monkeypatch):
    import termseries.browser as browser
    import termseries.browser.server as server_module
    import termseries.cli as cli
    from tests.chart.modes.test_aligned import DATA

    fetch = Mock(
        side_effect=lambda names, period, **kwargs: dict.fromkeys(names, DATA["A"])
    )
    monkeypatch.setattr(cli, "fetch_yahoo_series", fetch)
    monkeypatch.setattr(browser, "render_html", Mock(return_value="<html></html>"))

    def serve(render, symbols, open_browser, **options):
        render(["A", "B"])
        assert fetch.call_count == 1
        render(["B", "A"])
        assert fetch.call_count == 1
        render(["B", "A", "C"])
        assert fetch.call_args.args[0] == ["C"]
        assert fetch.call_count == 2
        options["refresh"](["B", "A", "C"])
        assert fetch.call_args.args[0] == ["B", "A", "C"]
        assert fetch.call_count == 3

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    result = CliRunner().invoke(
        app, ["--backend", "plotly", "--serve", "yahoo", "A", "B"]
    )
    assert result.exit_code == 0, result.output


def test_invalid_selections_do_not_reach_callbacks():
    render, view = Mock(), Mock()
    with make_server(render, ["A"], view=view) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/"
        try:
            for path in ["chart?items=[]", "chart?items=[1]", "view?state=[]"]:
                with pytest.raises(HTTPError) as error:
                    urlopen(base + path, timeout=5)
                assert error.value.code == 400
                error.value.close()
        finally:
            server.shutdown()
            thread.join()
    render.assert_not_called()
    view.assert_not_called()


@pytest.mark.parametrize("quiet", [True, False])
def test_serve_viewer_uses_bound_port_and_stops_cleanly(monkeypatch, capsys, quiet):
    from termseries.browser import server

    opened = Mock()
    listener = Mock(server_port=8123)
    listener.serve_forever.side_effect = KeyboardInterrupt
    listener.__enter__ = Mock(return_value=listener)
    listener.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(server, "make_server", Mock(return_value=listener))
    monkeypatch.setattr(server.webbrowser, "open", opened)
    server.serve_viewer(Mock(), ["AAPL"], not quiet, host="0.0.0.0", quiet=quiet)
    listener.serve_forever.assert_called_once()
    listener.__exit__.assert_called_once_with(None, None, None)
    out = capsys.readouterr().out
    if quiet:
        assert out == ""
        opened.assert_not_called()
    else:
        opened.assert_called_once_with("http://127.0.0.1:8123/")
        assert "Listening on 0.0.0.0:8123" in out
        assert "http://127.0.0.1:8123/" in out
