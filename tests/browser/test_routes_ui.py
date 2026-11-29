"""Routes list (Planned and Drafts), discard of the current route, draft_id sessions, no explainer notes (invented data)."""
import os

from test_book import _calls, _panel, _q
from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401
from test_saved_plans_ui import _open_list, _saved, _setup

PRIVATE_NOTE = "5 option(s) dropped because they break a rule (bike_peak_hours)"


def _draft(i, name, options=4):
    return {"id": f"d{i}", "status": "draft", "name": name, "created_at": f"2026-12-0{i}T09:00:00+00:00", "updated_at": f"2026-12-0{i}T09:41:00+00:00",
            "origin": "Start", "destination": "Ziel", "when": "2026-12-05T07:30:00+01:00", "selected_option_id": None, "selected": None, "options": options}


def _rows(page):
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length >= 1")


def test_routes_list_has_a_planned_and_a_drafts_group(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(3, "Weekend away"), _draft(4, "Ziel, Sat 05.12. 07:30"), _draft(2, "Museum, Sat 05.12. 10:00", 1)])
    assert _q(page, "details.saved > summary").inner_text() == "Routes"
    _open_list(page); _rows(page)
    assert _q(page, ".route-group .group-title").evaluate_all("els => els.map((e) => e.textContent)") == ["Planned", "Drafts"]
    planned, drafts = _q(page, ".route-group.planned .saved-item"), _q(page, ".route-group.draft .saved-item")
    assert planned.count() == 1 and drafts.count() == 2
    d0 = drafts.nth(0).inner_text()
    assert d0.startswith("Ziel, Sat 05.12. 07:30") and "4 options" in d0 and "updated 10:41" in d0 and "Open" in d0 and "Discard" in d0 and "calendar" not in d0
    assert "1 option " in drafts.nth(1).inner_text() + " " and "Add to calendar" in planned.nth(0).inner_text()
    assert _q(page, ".route-group.draft .chips").count() == 0


def test_open_a_draft_calls_plan_open_with_its_id(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_draft(4, "Ziel, Sat 05.12. 07:30")])
    page.evaluate("window.openData = Object.assign({}, window.openData, { plan: Object.assign({}, window.openData.plan, { saved_id: undefined, draft_id: 'd4', selected_option_id: undefined }) })")
    _open_list(page); _rows(page)
    _q(page, ".route-group.draft button.saved-open").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_open", {"id": "d4"}, None, False, True]]


def test_discarding_a_draft_from_the_list_asks_first(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_draft(4, "A"), _draft(3, "B")])
    _open_list(page); _rows(page)
    _q(page, ".saved-item >> nth=0 >> button.saved-delete").click()
    assert "Discard?" in _q(page, ".saved-item >> nth=0").inner_text() and _calls(page) == []
    _q(page, ".saved-item >> nth=0 >> button.saved-delete-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.route-group.draft .saved-item').length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_discard", {"id": "d4"}, None, False, True]]


def test_discard_current_plan_confirms_inline_and_clears_the_panel(browser):
    page = _panel(browser, plan=dict(PLAN, draft_id="d9"))
    assert _q(page, ".list-head button.discard-plan").count() == 1
    _q(page, ".list-head button.discard-plan").click()
    assert "Discard?" in _q(page, ".list-head").inner_text() and _calls(page) == []
    _q(page, ".list-head button.discard-no").click()
    assert _q(page, ".list-head button.discard-plan").count() == 1 and _calls(page) == []
    _q(page, ".list-head button.discard-plan").click()
    _q(page, ".list-head button.discard-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 0")
    assert _calls(page) == [["hamburg_mobility", "plan_discard", {"draft_id": "d9"}, None, False, True]]
    assert "No trip planned yet" in _q(page, ".list-head").evaluate("e => e.parentNode.innerText")


def test_discard_of_an_opened_planned_trip_sends_its_id_and_a_plan_without_ids_has_no_button(browser):
    page = _panel(browser, plan=dict(PLAN, saved_id="s2"))
    _q(page, ".list-head button.discard-plan").click(); _q(page, ".list-head button.discard-yes").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page)[0][2] == {"id": "s2"}
    page2 = _panel(browser, plan=PLAN)
    assert _q(page2, "button.discard-plan").count() == 0


def test_the_form_sends_the_draft_id_on_replans_and_not_on_a_new_trip(browser):
    page = _page(browser, PLAN)
    page.evaluate("window.planReply = { draft_id: 'd1' }")
    page.fill("input[name=destination]", "Dov Ziel"); page.press("input[name=destination]", "Tab")
    page.evaluate("window.sentAll = []")
    page.click("button[type=submit]"); page.wait_for_function("window.sentAll.length === 1")
    assert "draft_id" not in page.evaluate("window.sentAll[0]")  # the first plan of a session
    page.fill("input[name=destination]", "Dov Zwei"); page.press("input[name=destination]", "Tab")
    page.wait_for_function("window.sentAll.length === 2")
    assert page.evaluate("window.sentAll[1].draft_id") == "d1"  # an auto re-plan updates the draft
    page.fill("input[name=destination]", "")  # a new trip: To is cleared
    page.fill("input[name=destination]", "Dov Drei")
    page.click("button[type=submit]"); page.wait_for_function("window.sentAll.length === 3")
    assert "draft_id" not in page.evaluate("window.sentAll[2]")


def test_no_explainer_notes_for_a_plan_with_options_and_no_trip_found_without(browser):
    plan = dict(PLAN, notes=[PRIVATE_NOTE, "car_share: skipped, trip under 5 km"])
    page = _page(browser, plan)
    assert PRIVATE_NOTE not in page.inner_text("body") and "skipped" not in page.inner_text("body")
    page.evaluate("window.planReply = { notes: ['car_share: skipped, trip under 5 km'] }")
    page.fill("input[name=destination]", "Dov Ziel"); page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    assert "skipped" not in page.inner_text("body")  # not from the plan response either
    empty = dict(plan, options=[], notes=["5 option(s) dropped because they break a rule (bike_peak_hours)"])
    page2 = _page(browser, empty)
    line = page2.locator(".no-trip")
    assert line.inner_text() == "No trip found" and "bike_peak_hours" in line.get_attribute("title")
    assert "bike_peak_hours" not in page2.inner_text("body") and page2.locator(".opt").count() == 0


def test_screenshot_routes_list_dark(browser):
    page = _panel(browser, plan=dict(PLAN, draft_id="d4"))
    _setup(page, [_saved(3, "Weekend away"), _saved(2, "Pickup trip", "bike_transit-1"), _draft(4, "Ziel, Sat 05.12. 07:30"), _draft(1, "Museum, Sat 05.12. 10:00", 1)])
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c');
      hm.style.setProperty('--primary-text-color', '#e1e1e1'); hm.style.setProperty('--primary-background-color', '#111'); }""")
    _open_list(page); _rows(page)
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_routes.png")


def _route_data(**plan_kw):
    return dict(DATA, plan=dict(PLAN, **plan_kw), map_provider="osm")


def _planned_data():
    one = PLAN["options"][1]
    return _route_data(options=[one], saved_id="s2", selected_option_id=one["id"])


def _draft_data():
    return _route_data(draft_id="d4", selected_option_id=None)


def _option_count(page):
    return page.evaluate("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length")


def _go(page, query, event="location-changed"):
    page.evaluate("([q, ev]) => { history.pushState({}, '', q); window.dispatchEvent(ev === 'popstate' ? new PopStateEvent('popstate') : new Event(ev)); }", [query, event])


def test_discard_of_a_route_the_service_does_not_know_is_a_successful_discard(browser):
    page = _panel(browser, plan=dict(PLAN, draft_id="d9"))
    _setup(page, [_draft(9, "Gone"), _draft(8, "Other")])
    _open_list(page); _rows(page)
    page.evaluate("window.saved = window.saved.slice(1); window.failSvc = 'plan_discard'; window.failWith = new Error(\"Unknown route id 'd9'\")")
    _q(page, ".list-head button.discard-plan").click()
    _q(page, ".list-head button.discard-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 0")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 1")  # list refreshed
    assert "Unknown" not in _q(page, ".list-head").evaluate("e => e.parentNode.innerText") and "".join(_q(page, ".fb-err").all_inner_texts()) == ""
    assert "No trip planned yet" in _q(page, ".list-head").evaluate("e => e.parentNode.innerText")


def test_route_link_opens_a_planned_trip_with_its_option_selected(browser):
    page = _panel(browser, opened=_planned_data(), query="?route=s2")
    page.wait_for_function("window.calls.length === 1 && document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_open", {"id": "s2"}, None, False, True]]
    assert _q(page, ".opt.sel").count() == 1
    assert "route=s2" in page.url  # the address stays shareable and a reload reopens it


def test_route_link_opens_a_draft_with_all_options_and_discard_clears_the_parameter(browser):
    page = _panel(browser, opened=_draft_data(), query="?route=d4")
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_open", {"id": "d4"}, None, False, True]]
    assert _option_count(page) == len(PLAN["options"]) and "route=d4" in page.url
    _q(page, ".list-head button.discard-plan").click()
    _q(page, ".list-head button.discard-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 0")
    assert "route=" not in page.url


def test_route_link_while_the_panel_is_open_switches_the_route(browser):
    page = _panel(browser, opened=_planned_data(), query="?route=s2")
    page.wait_for_function("window.calls.length === 1 && document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 1")
    page.evaluate("window.openData = %s" % __import__("json").dumps(_draft_data()))
    _go(page, "?route=d4")
    page.wait_for_function("window.calls.length === 2 && document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length > 1")
    assert _calls(page)[1][2] == {"id": "d4"} and "route=d4" in page.url
    page.evaluate("window.openData = %s" % __import__("json").dumps(_planned_data()))
    _go(page, "?route=s2", "popstate")  # back button
    page.wait_for_function("window.calls.length === 3 && document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 1")
    assert _calls(page)[2][2] == {"id": "s2"}


def test_route_link_with_an_unknown_id_shows_the_error_and_keeps_the_form(browser):
    page = _panel(browser, query="?route=zz", fresh=True, pre=lambda p: p.add_init_script(
        "window.failSvc = 'plan_open'; window.failWith = new Error(\"Unknown saved plan id 'zz'\")"))
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.route-link-err')")
    assert _q(page, ".route-link-err").inner_text() == "Unknown saved plan id 'zz'"
    assert _calls(page) == [] and _q(page, "form").count() == 1
