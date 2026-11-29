"""Editing legs of one trip: select a range, replace or remove it, reset. hass.callService is mocked."""
import os

from test_book import _calls, _panel, _q
from test_gm_style import DATA, P, PLAN, _leg, _option, _page, _texts, browser  # noqa: F401


def _legs():
    return [_leg("walk", 5, P[0], P[1], "Home", "Hauptbahnhof", 600, distance_m=400),
            _leg("s_bahn", 25, P[1], P[2], "Hauptbahnhof", "Hamburg Dammtor", 605, line="S1", route_color="00a650", route_text_color="ffffff", stops=3),
            _leg("regional_rail", 85, P[2], P[3], "Hamburg Dammtor", "Essen Hbf", 635, line="ICE 1", route_color="e2001a", route_text_color="ffffff", stops=2),
            _leg("walk", 10, P[3], P[4], "Essen Hbf", "Ziel", 720, distance_m=700)]


def _plan(edited=False):
    opt = _option(0, "transit", _legs(), "x")
    if edited:
        opt["edited"] = True
        opt["legs"][-1] = dict(_leg("car", 25, P[3], P[4], "Essen Hbf", "Ziel", 720), label="Pickup", edited=True)
    return dict(PLAN, options=[opt])


def _open(page):
    _q(page, ".opt").first.click(position={"x": 20, "y": 10})
    _q(page, "button.edit-legs").click()


def _tap(page, i):
    _q(page, ".opt .detail .conn").nth(i).click(position={"x": 60, "y": 8})


def test_select_a_contiguous_range_and_replace_sends_the_service_data(browser):
    page = _panel(browser, plan=_plan(), mode="ok")
    _open(page)
    _tap(page, 2)
    _tap(page, 3)
    assert _q(page, ".opt .detail .conn.sel").count() == 2
    _q(page, "button.edit-replace").click()
    assert _q(page, ".edit-minutes").input_value() == "95"  # the span of the selected legs: 10:35 to 12:10 is 95 min
    _q(page, ".mode-chip[data-mode=car]").click()
    _q(page, ".edit-label").fill("Pickup")
    _q(page, ".edit-minutes").fill("25")
    _q(page, "button.edit-save").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "edit_legs", {"option_id": "transit-0", "first_leg": 2, "last_leg": 3, "action": "replace",
                                                               "mode": "car", "label": "Pickup", "duration_min": 25}, None, False, True]]


def test_remove_is_only_enabled_at_the_start_or_the_end(browser):
    page = _panel(browser, plan=_plan())
    _open(page)
    remove = _q(page, "button.edit-remove")
    assert remove.is_disabled()  # nothing selected
    _tap(page, 1)
    assert remove.is_disabled()  # a middle leg
    _tap(page, 3)  # now legs 1..3: touches the end
    assert remove.is_enabled()
    _tap(page, 2)  # inside the range: just the middle leg 2 again
    assert remove.is_disabled()
    _tap(page, 0)  # legs 0..2: touches the start
    assert remove.is_enabled()
    _tap(page, 3)  # tapping outside extends: legs 0..3 is the whole trip
    assert remove.is_disabled()
    _tap(page, 3)  # tapping inside selects just that leg (the last one)
    assert remove.is_enabled()
    remove.click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page)[0][2] == {"option_id": "transit-0", "first_leg": 3, "last_leg": 3, "action": "remove"}


def test_reset_is_shown_only_for_an_edited_option(browser):
    page = _panel(browser, plan=_plan())
    _q(page, ".opt").first.click(position={"x": 20, "y": 10})
    assert _q(page, "button.reset-legs").count() == 0
    page = _panel(browser, plan=_plan(edited=True))
    _q(page, ".opt").first.click(position={"x": 20, "y": 10})
    assert _q(page, "button.reset-legs").count() == 1
    _q(page, "button.reset-legs").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "reset_legs", {"option_id": "transit-0"}, None, False, True]]


def test_edited_leg_shows_its_label_mode_icon_and_a_pencil(browser):
    page = _panel(browser, plan=_plan(edited=True))
    rows = _q(page, ".opt .legs li.lleg").evaluate_all("els => els.map((e) => [...e.querySelectorAll('.ltext, .ldur')].map((x) => x.textContent.trim()).filter(Boolean).join(' · '))")
    assert rows[-1] == "Pickup · 25 min"
    last = _q(page, ".opt .legs li.lleg").last
    assert last.locator("svg[data-icon=car]").count() == 1 and last.locator(".pencil svg").count() == 1
    assert _q(page, ".opt .legs li .pencil").count() == 1  # only the edited leg


def test_edit_error_is_shown_and_nothing_else_changes(browser):
    page = _panel(browser, plan=_plan(), mode="error")
    _open(page)
    _tap(page, 3)
    _q(page, "button.edit-remove").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.edit-err')")
    assert "Proposal expired" in _q(page, ".edit-err").inner_text()


def test_bike_park_badge_only_when_bookable_daily(browser):
    bike = _leg("bike", 10, P[0], P[1], "Home", "Hbf", 600, distance_m=2500, carries_bike=False)
    rail = _leg("regional_rail", 30, P[1], P[4], "Hbf", "Ziel", 612, line="RE8", carries_bike=False)
    a, b = _option(0, "bike_park", [bike, rail], "a"), _option(1, "bike_park", [bike, rail], "b")
    a["bike_parking"] = {"stop": "Hbf", "secured": 40, "bookable_daily": True}
    b["bike_parking"] = {"stop": "Hbf", "secured": 40, "bookable_daily": False}
    page = _page(browser, dict(PLAN, options=[a, b]))
    assert page.locator(".opt >> nth=0 >> .pbadge").get_attribute("title") == "Secured bike parking, bookable daily"
    assert page.locator(".opt >> nth=0 >> .pbadge").inner_text() == "P"
    assert page.locator(".opt >> nth=1 >> .pbadge").count() == 0


def test_screenshot_ice_then_pickup(browser):
    page = _panel(browser, plan=_plan(edited=True))
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c');
      hm.style.setProperty('--primary-text-color', '#e1e1e1'); hm.style.setProperty('--primary-background-color', '#111'); }""")
    _q(page, ".opt").first.click(position={"x": 20, "y": 10})
    _q(page, "button.edit-legs").click()
    _tap(page, 2)
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_edit_legs.png")
