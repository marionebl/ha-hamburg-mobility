"""Clicking a base-map place on Google fills the first empty field and plans (the Google stub; Leaflet has no clickable places)."""
from test_gm_style import PLAN, _page, browser  # noqa: F401


def _poi(page, pid):
    page.evaluate("""(pid) => { window.stopped = false; __g.map.h.click({ placeId: pid, latLng: { lat: () => 53.6, lng: () => 9.9 }, stop: () => { window.stopped = true; } }); }""", pid)


def _sent_all(page):
    page.wait_for_timeout(1000)
    return page.evaluate("window.sentAll || []")


def test_poi_fills_to_when_empty_stops_google_and_plans_once(browser):
    page = _page(browser, PLAN, google=True)
    _poi(page, "p1")
    assert page.evaluate("window.stopped") is True
    page.wait_for_function("document.querySelector('input[name=destination]').value === 'Museum p1'")
    assert page.evaluate("window.placeCalls") == ["p1"]
    sent = _sent_all(page)
    assert len(sent) == 1 and sent[0]["destination"] == "place:p1"  # a plan is shown, so this is a commit for the auto re-plan


def test_poi_fills_a_stop_then_from_then_replaces_to(browser):
    page = _page(browser, PLAN, google=True)
    page.fill("input[name=destination]", "Blankenese"); page.keyboard.press("Tab")
    page.click("button.add-stop")
    _poi(page, "p2")
    page.wait_for_function("document.querySelector('input[name=stop]').value === 'Museum p2'")
    assert page.input_value("input[name=destination]") == "Blankenese" and page.input_value("input[name=origin]") == ""
    _poi(page, "p3")
    page.wait_for_function("document.querySelector('input[name=origin]').value === 'Museum p3'")
    assert page.input_value("input[name=stop]") == "Museum p2"
    page.wait_for_timeout(300)
    _poi(page, "p4")
    page.wait_for_function("document.querySelector('input[name=destination]').value === 'Museum p4'")
    assert page.input_value("input[name=origin]") == "Museum p3"
    page.evaluate("window.sentAll = []")
    page.click("button[type=submit]")
    page.wait_for_function("window.sentAll.length >= 1")
    data = page.evaluate("window.sentAll[0]")
    assert data["origin"] == "place:p3" and data["via"] == ["place:p2"] and data["destination"] == "place:p4"


def test_a_click_without_a_place_id_does_nothing(browser):
    page = _page(browser, PLAN, google=True)
    page.evaluate("window.stopped = false; __g.map.h.click({ latLng: { lat: () => 53.6, lng: () => 9.9 }, stop: () => { window.stopped = true; } })")
    page.wait_for_timeout(200)
    assert page.evaluate("window.stopped") is False and page.input_value("input[name=destination]") == ""
    assert not page.evaluate("window.placeCalls || []") and not _sent_all(page)


def test_with_no_plan_yet_a_clicked_place_plans_at_once(browser):
    page = _page(browser, None, google=True)
    _poi(page, "p5")
    page.wait_for_function("(window.sentAll || []).length === 1")
    assert page.evaluate("window.sentAll[0].destination") == "place:p5" and "origin" not in page.evaluate("window.sentAll[0]")  # no origin: home
