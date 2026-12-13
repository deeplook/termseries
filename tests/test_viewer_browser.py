"""Repeatable browser regressions with local fixture data, never Yahoo traffic."""

from datetime import datetime, timedelta, timezone
from threading import Thread

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import Error, sync_playwright

from termseries.browser import render_html
from termseries.viewer import prepare_view
from termseries.viewer_server import make_server

pytestmark = pytest.mark.browser


@pytest.fixture()
def page():
    generation = {"value": 0}

    def data(symbols):
        return {
            name: [
                (
                    datetime(2023, 1, 1, tzinfo=timezone.utc) + timedelta(days=30 * i),
                    float(10 * (n + 1) + i + generation["value"] * 100),
                )
                for i in range(30)
            ]
            for n, name in enumerate(symbols)
        }

    def render(symbols):
        return render_html(data(symbols), (4, 2), "30mo", controls=True, live=True)

    def view(symbols, state):
        selected = {
            name: points
            for name, points in data(symbols).items()
            if name in state["included"]
        }
        settings = {
            k: v
            for k, v in state.items()
            if k
            in (
                "mode",
                "cycle",
                "ridge_values",
                "ridge_layout",
                "rank_ties",
                "line_style",
                "aligned_values",
            )
        }
        return prepare_view(selected, (4, 2), "30mo", settings)

    def refresh(symbols):
        generation["value"] += 1
        return render(symbols)

    with make_server(render, ["A", "B", "C"], view=view, refresh=refresh) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(headless=True)
                except Error as exc:
                    if "Executable doesn" in str(exc):
                        pytest.skip("Run playwright install chromium --only-shell")
                    raise
                page = browser.new_page(viewport={"width": 1200, "height": 850})
                page.goto(f"http://127.0.0.1:{server.server_port}/chart")
                page.wait_for_function(
                    "document.getElementById('chart').data?.length===3"
                )
                yield page
                browser.close()
        finally:
            server.shutdown()
            thread.join()


def test_palette_and_seasonal_colors(page):
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#colors", "Set2")
    page.wait_for_function(
        "document.getElementById('chart').data[0].line.color==='#66c2a5'"
    )
    page.select_option("#mode", "seasonal")
    page.wait_for_function(
        "document.getElementById('chart').layout.title.text.startsWith('Seasonal')"
    )
    colors = page.evaluate("document.getElementById('chart').data.map(t=>t.line.color)")
    assert len(set(colors[:3])) == 3
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def test_ticker_reload_preserves_controls(page):
    page.select_option("#mode", "ridge")
    page.locator("#mode-settings").evaluate("el => el.open = true")
    page.select_option("#cycle", "quarter")
    page.locator("#mode-settings").evaluate("el => el.open = true")
    page.select_option("#ridge_layout", "overlay")
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#colors", "Set2")
    page.locator("#settings").evaluate("el => el.open = true")
    page.locator("#theme-toggle").click()
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#legend_clicks", "series")
    page.fill("#series", "NVDA TSLA")
    page.press("#series", "Enter")
    page.wait_for_function(
        "document.getElementById('series')?.value==='NVDA, TSLA' && "
        "document.getElementById('chart')?.data?.length>0"
    )
    assert page.input_value("#mode") == "ridge"
    assert page.input_value("#cycle") == "quarter"
    assert page.input_value("#ridge_layout") == "overlay"
    assert page.input_value("#colors") == "Set2"
    assert page.input_value("#theme") == "dark"
    assert page.input_value("#legend_clicks") == "series"
    assert page.locator("#error").text_content() == ""


def test_calculation_selection_recomputes_rank_visibility_does_not(page):
    page.select_option("#mode", "rank")
    page.wait_for_function(
        "document.getElementById('chart').data[0].customdata?.[0]===3"
    )
    page.locator("#mode-settings").evaluate("el => el.open = true")
    page.select_option("#calculation", ["A", "B"])
    page.wait_for_function(
        "document.getElementById('chart').data[0].customdata?.[0]===2"
    )
    page.locator("#mode-settings").evaluate("el => el.open = false")
    page.locator(".legendtoggle").nth(1).click()
    page.wait_for_function(
        "document.getElementById('chart').data[2].visible==='legendonly'"
    )
    assert page.evaluate("document.getElementById('chart').data[0].customdata[0]") == 2
    page.select_option("#mode", "relative")
    page.wait_for_function("document.getElementById('chart').data[0].name==='A/B'")


def test_reload_retains_compatible_calculation_selection(page):
    page.select_option("#mode", "rank")
    page.locator("#mode-settings").evaluate("el => el.open = true")
    page.select_option("#calculation", ["A", "B"])
    page.locator("#mode-settings").evaluate("el => el.open = false")
    page.locator(".legendtoggle").nth(1).click()
    page.fill("#series", "A B D")
    page.press("#series", "Enter")
    page.wait_for_function(
        "document.getElementById('series')?.value==='A, B, D' && "
        "document.getElementById('chart')?.data?.[0]?.customdata?.[0]===2"
    )
    assert page.locator("#calculation option:checked").all_text_contents() == ["A", "B"]


def test_csv_live_reload_with_quoted_paths_and_multiple_columns(tmp_path, monkeypatch):
    import shlex

    from typer.testing import CliRunner

    import termseries.viewer_server as server_module
    from termseries.cli import app

    first = tmp_path / "First Readings.csv"
    second = tmp_path / "Second Readings.csv"
    content = "timestamp,temp,humidity\n2024-01-01,10,40\n2024-01-02,12,45\n"
    first.write_text(content)
    second.write_text(content)
    captured = {}

    def serve(render, inputs, open_browser, **options):
        captured["server"] = make_server(
            render, inputs, source=options["source"], view=options["view"]
        )

    monkeypatch.setattr(server_module, "serve_viewer", serve)
    result = CliRunner().invoke(
        app,
        [
            "--backend",
            "plotly",
            "--serve",
            "csv",
            str(first) + ":temp,humidity",
            "--last",
            "max",
        ],
    )
    assert result.exit_code == 0, result.output
    with captured["server"] as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(headless=True)
                except Error as exc:
                    if "Executable doesn" in str(exc):
                        pytest.skip("Run playwright install chromium --only-shell")
                    raise
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/chart")
                page.wait_for_function(
                    "document.getElementById('chart').data?.length===2"
                )
                assert ".csv:temp,humidity" in page.input_value("#series")
                assert "CSV columns" in page.locator("#mode-note").text_content()
                assert page.locator("#load").count() == 0
                page.fill("#series", shlex.join([str(second) + ":temp,humidity"]))
                page.press("#series", "Enter")
                page.wait_for_function(
                    "document.getElementById('chart')?.data?.[0]?.name"
                    ".includes('Second Readings')"
                )
                assert len(page.evaluate("document.getElementById('chart').data")) == 2
                assert page.locator("#error").text_content() == ""
                browser.close()
        finally:
            server.shutdown()
            thread.join()


def test_refresh_discards_cached_views_and_preserves_controls(page):
    assert page.evaluate("document.getElementById('chart').data[0].y[0]") == 10
    page.select_option("#mode", "indexed")
    page.wait_for_function(
        "document.getElementById('chart').layout.title.text.startsWith('Indexed')"
    )
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#colors", "Set2")
    page.click("#refresh")
    page.wait_for_function(
        "document.getElementById('chart')?.data?.[0]?.line.color==='#66c2a5' && "
        "document.getElementById('refresh')?.disabled===false"
    )
    page.select_option("#mode", "absolute")
    page.wait_for_function("document.getElementById('chart').data[0].y[0]===110")
    assert page.input_value("#colors") == "Set2"


def test_reload_failure_retains_chart_and_recovers(page):
    before = page.evaluate("document.getElementById('chart').data.map(t=>t.name)")
    page.route(
        "**/chart?*",
        lambda route: route.fulfill(status=400, body="<p>Source unavailable</p>"),
    )
    page.fill("#series", "BAD")
    page.press("#series", "Enter")
    page.wait_for_function(
        "document.getElementById('error').textContent.includes('Source unavailable')"
    )
    assert (
        page.evaluate("document.getElementById('chart').data.map(t=>t.name)") == before
    )
    assert page.locator("#chart").is_visible()
    assert not page.locator("#series").get_attribute("readonly")
    page.click("#revert")
    assert page.input_value("#series") == "A, B, C"
    page.unroute("**/chart?*")
    page.fill("#series", "D E")
    page.press("#series", "Enter")
    page.wait_for_function(
        "document.getElementById('series')?.value==='D, E' && "
        "document.getElementById('chart')?.data?.length===2"
    )
    assert page.locator("#error").text_content() == ""


def test_control_tooltips_support_hover_keyboard_and_escape(page):
    page.locator("#mode-settings").evaluate("el => el.open = true")
    control = page.locator("#calculation")
    control.focus()
    tip = page.locator("#control-tip")
    assert tip.is_visible()
    assert "Excluding B" in tip.text_content()
    assert "no fetch" in tip.text_content()
    assert control.get_attribute("aria-describedby") == "help-calculation"
    page.keyboard.press("Escape")
    assert not tip.is_visible()
    page.locator("#refresh").hover()
    assert tip.is_visible()
    assert "Fetch fresh data" in tip.text_content()
    assert page.evaluate(
        "(() => {const r=document.getElementById('control-tip')"
        ".getBoundingClientRect();return r.left>=0&&r.right<=innerWidth;})()"
    )
    for control in page.locator(
        "#controls input:not([type=hidden]), #controls select, #controls button"
    ).all():
        assert control.get_attribute("aria-describedby")


def test_compact_toolbar_and_settings_panel(page):
    assert not page.locator("#settings").get_attribute("open")
    assert page.locator("#visible").count() == 0
    assert page.locator("#load").count() == 0
    assert page.locator("#series").get_attribute("placeholder") == "Press Enter to load"
    assert page.evaluate("document.querySelector('header').offsetHeight") < 120
    page.locator("#settings-toggle").click()
    assert page.locator("#colors").is_visible()
    assert not page.locator("#calculation").is_visible()
    page.locator("#mode-settings-toggle").click()
    assert page.locator("#calculation").is_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.keyboard.press("Escape")
    assert not page.locator("#calculation").is_visible()


@pytest.mark.parametrize("mode", ["seasonal", "ridge"])
def test_legend_clicks_toggle_curve_or_whole_source(page, mode):
    page.select_option("#mode", mode)
    page.wait_for_function(
        f"document.getElementById('chart').layout.title.text.startsWith('{mode.title()}')"
    )
    page.locator(".legendtoggle").first.click()
    page.wait_for_function(
        "document.getElementById('chart').data[0].visible==='legendonly'"
    )
    # Other curves from the same source remain visible in individual mode.
    assert page.evaluate(
        "(() => {const c=document.getElementById('chart');"
        "return c.data.some(t=>t.name?.startsWith('A (')"
        "&&t.visible!=='legendonly');})()"
    )
    page.locator("#settings-toggle").click()
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#legend_clicks", "series")
    page.keyboard.press("Escape")
    page.wait_for_function(
        "document.getElementById('chart').data[0].legendgroup==='[\"A\"]'"
    )
    page.locator(".legendtoggle").first.click()
    page.wait_for_function(
        "document.getElementById('chart').data.filter(t=>t.legendgroup==='[\"A\"]').every(t=>t.visible==='legendonly')"
    )
    assert page.evaluate(
        "document.getElementById('chart').data.some(t=>t.legendgroup==='[\"B\"]'&&t.visible!=='legendonly')"
    )
    assert page.locator("#calculation option:checked").all_text_contents() == [
        "A",
        "B",
        "C",
    ]


@pytest.mark.parametrize("mode", ["seasonal", "ridge"])
def test_shift_legend_click_toggles_source_from_individual_mode(page, mode):
    page.select_option("#mode", mode)
    page.wait_for_function(
        f"document.getElementById('chart').layout.title.text.startsWith('{mode.title()}')"
    )
    page.locator(".legendtoggle").first.click()
    page.wait_for_function(
        "document.getElementById('chart').data[0].visible==='legendonly'"
    )
    # Mixed visibility: Shift-click hides all remaining curves from A.
    page.locator(".legendtoggle").first.click(modifiers=["Shift"])
    page.wait_for_function(
        "document.getElementById('chart').data.filter(t=>t.name?.startsWith('A ('))"
        ".every(t=>t.visible==='legendonly')"
    )
    assert page.evaluate(
        "document.getElementById('chart').data.some(t=>t.name?.startsWith('B (')"
        "&&t.visible!=='legendonly')"
    )
    page.locator(".legendtoggle").first.click(modifiers=["Shift"])
    page.wait_for_function(
        "document.getElementById('chart').data.filter(t=>t.name?.startsWith('A ('))"
        ".every(t=>t.visible===true)"
    )
    # Re-render and check that handlers are not accumulated or lost.
    page.locator("#settings").evaluate("el => el.open = true")
    page.select_option("#colors", "Set2")
    page.wait_for_function(
        "document.getElementById('chart').data[0].line.color==='#66c2a5'"
    )
    page.keyboard.press("Escape")
    page.locator(".legendtoggle").first.click(modifiers=["Shift"])
    page.wait_for_function(
        "document.getElementById('chart').data.filter(t=>t.name?.startsWith('A ('))"
        ".every(t=>t.visible==='legendonly')"
    )
    assert page.locator("#calculation option:checked").all_text_contents() == [
        "A",
        "B",
        "C",
    ]


def test_chart_and_mode_settings_are_separate_and_contextual(page):
    page.locator("#settings-toggle").click()
    assert page.locator("#colors").is_visible()
    assert not page.locator("#calculation").is_visible()
    page.select_option("#mode", "ridge")
    page.locator("#mode-settings-toggle").click()
    assert page.locator("#cycle").is_visible()
    assert page.locator("#ridge_values").is_visible()
    assert not page.locator("#colors").is_visible()
    assert "Ridge · Yahoo price series" in page.locator("#mode-note").text_content()
    page.select_option("#mode", "absolute")
    assert not page.locator("#cycle").is_visible()
    assert not page.locator("#ridge_values").is_visible()
    assert "Absolute · Yahoo price series" in page.locator("#mode-note").text_content()
    page.keyboard.press("Escape")
    assert not page.locator("#calculation").is_visible()


def test_reload_settings_preserve_interval_and_pause(page):
    page.locator("#settings-toggle").click()
    field = page.locator("#reload-interval")
    field.fill("0.5m")
    field.press("Enter")
    assert "Use 0" in page.locator("#reload-error").inner_text()
    field.fill("5m")
    field.press("Enter")
    assert page.locator("#reload-status").inner_text() == "Every 300s"
    page.locator("#auto-reload").click()
    assert page.locator("#reload-status").inner_text() == "Reload paused"
    page.locator("#settings-toggle").click()
    page.locator("#refresh").click()
    page.wait_for_function("document.getElementById('chart').data?.length===3")
    assert page.locator("#reload-status").inner_text() == "Reload paused"
    page.locator("#settings-toggle").click()
    assert page.locator("#reload-interval").input_value() == "300s"


def test_theme_button_cycles_and_reset_restores_default(page):
    page.emulate_media(color_scheme="light")
    button = page.locator("#theme-toggle")
    assert page.locator("#theme-label").inner_text() == "Auto"
    for value in ("dark", "light", "auto"):
        button.click()
        assert page.locator("#theme").input_value() == value
        assert page.locator("#theme-label").inner_text() == value.title()
        page.wait_for_function(
            "expected => document.documentElement.style.colorScheme === expected",
            arg="light" if value == "auto" else value,
        )
    page.locator("#settings-toggle").click()
    page.locator("#theme-toggle").click()
    assert page.locator("#theme-label").inner_text() == "Dark"
    page.locator("#settings").evaluate("el => el.open = true")
    page.locator("#reset").click()
    assert page.locator("#theme-label").inner_text() == "Auto"


def test_added_ticker_is_plotted_and_used_by_refresh(page):
    page.fill("#series", "A B C D")
    page.press("#series", "Enter")
    page.wait_for_function("document.getElementById('chart').data?.length===4")
    assert page.locator("#calculation option:checked").all_text_contents() == [
        "A",
        "B",
        "C",
        "D",
    ]
    page.locator("#refresh").click()
    page.wait_for_function(
        "document.getElementById('chart').data?.length===4 && "
        "document.getElementById('chart').data[0].y[0]===110"
    )
    assert page.locator("#series").input_value() == "A, B, C, D"


def test_refresh_preserves_manual_zoom(page):
    page.evaluate("""async () => {
        await Plotly.relayout(document.getElementById('chart'), {
            'xaxis.range': ['2023-04-01', '2023-10-01'],
            'yaxis.range': [12, 24],
            'xaxis.autorange': false, 'yaxis.autorange': false
        });
    }""")
    page.locator("#refresh").click()
    page.wait_for_function("document.getElementById('chart').data?.[0]?.y[0]===110")
    zoom = page.evaluate("""() => {
        const layout=document.getElementById('chart').layout;
        return {x:layout.xaxis.range,y:layout.yaxis.range};
    }""")
    assert zoom["x"] == ["2023-04-01", "2023-10-01"]
    assert zoom["y"] == [12, 24]


def test_reload_icon_buttons_have_accessible_state(page):
    refresh = page.locator("#refresh")
    assert refresh.get_attribute("aria-label") == "Refresh data now"
    assert refresh.locator("svg").count() == 1
    page.locator("#settings-toggle").click()
    field = page.locator("#reload-interval")
    field.fill("5m")
    field.press("Enter")
    toggle = page.locator("#auto-reload")
    assert toggle.locator("svg").count() == 1
    assert toggle.get_attribute("aria-pressed") == "true"
    assert toggle.get_attribute("aria-label") == "Pause auto-reload"
    toggle.click()
    assert toggle.get_attribute("aria-pressed") == "false"
    assert toggle.get_attribute("aria-label") == "Resume auto-reload"


def test_standalone_assets_and_auto_theme(page, tmp_path):
    """Both the viewer and specialized plots work from a file without a server."""
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    data = {"A": [(start, 1.0), (start + timedelta(days=1), 2.0)]}
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.emulate_media(color_scheme="dark")
    page.context.set_offline(True)
    path = tmp_path / "chart.html"
    path.write_text(render_html(data, (4, 1), "1d", mode="aligned"), encoding="utf-8")
    page.goto(path.as_uri())
    page.wait_for_function(
        "document.querySelector('.plotly-graph-div')?.layout?.paper_bgcolor === 'black'"
    )
    path = tmp_path / "viewer.html"
    path.write_text(render_html(data, (4, 1), "1d", controls=True), encoding="utf-8")
    page.goto(path.as_uri())
    page.wait_for_function("document.getElementById('chart').data?.length===1")
    page.select_option("#mode", "indexed")
    page.wait_for_function("document.getElementById('chart').data[0].y[0]===100")
    assert not errors
