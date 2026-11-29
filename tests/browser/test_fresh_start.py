"""The panel starts empty and shows only what it planned or opened; the saved list is the start screen."""
from test_book import _calls, _panel, _q
from test_gm_style import DATA, PLAN, browser  # noqa: F401
from test_saved_plans_ui import _saved

SHADOW = "document.querySelector('hamburg-mobility-panel').shadowRoot"


def _fresh(browser, saved=(), **kw):
    return _panel(browser, plan=PLAN, fresh=True, saved=saved, **kw)


def test_fresh_start_shows_no_plan_an_empty_form_and_the_expanded_list(browser):
    page = _fresh(browser, [_saved(2, "Older trip"), _saved(3, "Newer trip")])
    page.wait_for_function(f"{SHADOW}.querySelector('details.saved').open")
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.saved-item').length === 2")
    assert _q(page, ".opt").count() == 0 and "No trip planned yet" in _q(page, ".side").inner_text()
    assert _q(page, "input[name=destination]").input_value() == "" and _q(page, "input[name=origin]").input_value() == ""
    assert _q(page, ".saved-item .name").first.inner_text() == "Newer trip"  # newest first
    assert _q(page, ".saved-item >> nth=0 >> .chips .chip").count() == 3 and "03.12." in _q(page, ".saved-item").first.inner_text()


def test_tapping_a_row_opens_it_and_folds_the_list(browser):
    page = _fresh(browser, [_saved(2, "Pickup trip")])
    page.evaluate("([d]) => { window.openData = d; }", [dict(DATA, plan=dict(PLAN, saved_id="s2"), map_provider="osm")])
    page.wait_for_function(f"{SHADOW}.querySelector('.saved-item')")
    _q(page, ".saved-item .name").click()
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.opt').length >= 1")
    assert _calls(page)[0][1:3] == ["plan_open", {"id": "s2"}] and "route=s2" in page.url
    assert _q(page, "details.saved").get_attribute("open") is None


def test_a_plan_made_elsewhere_only_refreshes_the_list(browser):
    page = _fresh(browser, [_saved(2, "Pickup trip")])
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.saved-item').length === 1")
    page.evaluate("() => { window.saved = [...window.saved, { ...window.saved[0], id: 's9', name: 'From chat' }]; window.planUpdated(); }")
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.saved-item').length === 2")
    assert _q(page, ".opt").count() == 0  # the server's plan is not drawn


def test_a_plan_made_elsewhere_does_not_replace_the_shown_plan(browser):
    page = _fresh(browser, [_saved(2, "Pickup trip")])
    page.evaluate("([d]) => { window.openData = d; }", [dict(DATA, plan=dict(PLAN, saved_id="s2"), map_provider="osm")])
    _q(page, ".saved-item .name").click()
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.opt').length >= 1")
    ids = _q(page, ".opt").evaluate_all("(els) => els.map((e) => e.innerText)")
    other = dict(PLAN, options=PLAN["options"][:1], destination={"name": "Elsewhere", "lat": 1, "lon": 1})
    page.evaluate("([d]) => { window.cur = d; window.planUpdated(); }", [dict(DATA, plan=other, map_provider="osm")])
    page.wait_for_timeout(300)
    assert _q(page, ".opt").evaluate_all("(els) => els.map((e) => e.innerText)") == ids
    assert "Elsewhere" not in _q(page, "form.trip").inner_text() + _q(page, ".meta").first.inner_text()


def test_route_parameter_still_opens_the_route(browser):
    page = _panel(browser, plan=PLAN, query="?route=s2", opened=dict(DATA, plan=dict(PLAN, saved_id="s2"), map_provider="osm"))
    assert _q(page, ".opt").count() == len(PLAN["options"]) and "route=s2" in page.url


def test_planning_from_the_form_shows_the_result(browser):
    page = _fresh(browser)
    assert _q(page, ".opt").count() == 0
    page.fill("input[name=destination]", "Ziel")
    page.click("button[type=submit]")
    page.wait_for_function(f"{SHADOW}.querySelectorAll('.opt').length >= 1", timeout=8000)
    assert _q(page, ".opt").count() == len(PLAN["options"])
