"""Shortcut chip to plan to another person's live position (person.* entities, mocked hass). Invented people and coordinates."""
from test_gm_style import PLAN, _page, browser  # noqa: F401

ME = {"entity_id": "person.ada", "state": "home", "attributes": {"friendly_name": "Ada Example", "user_id": "u-ada", "latitude": 50.0, "longitude": 8.0}}
ZONES = {
    "zone.home": {"state": "0", "attributes": {"friendly_name": "Ada Base", "latitude": 50.0, "longitude": 8.0}},
    "zone.club": {"state": "0", "attributes": {"friendly_name": "Rowing Club", "latitude": 50.2, "longitude": 8.2}},
}


def _person(id_, name, uid="u-x", state="not_home", lat=None, lon=None):
    a = {"friendly_name": name}
    if uid:
        a["user_id"] = uid
    if lat is not None:
        a.update(latitude=lat, longitude=lon)
    return {"entity_id": f"person.{id_}", "state": state, "attributes": a}


def _hass(*people, me=ME):
    states = {p["entity_id"]: p for p in ([me] if me else []) + list(people)}
    states.update(ZONES)
    return {"user": {"id": "u-ada"}, "states": states}


def _chips(page):
    return page.eval_on_selector_all(".person-chip", "els => els.map(e => e.innerText.trim().replace(/\\s+/g, ' '))")


def _set(page, hass):
    page.evaluate("(h) => window.view.setHass(h)", hass)


def test_far_person_shows_first_name_and_distance(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.0, lon=8.0 + 1.3 / 71.6)))
    assert _chips(page) == ["Ben 1.3 km"]


def test_person_in_zone_shows_zone_name_and_home_label(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("ben", "Ben Sample", state="Rowing Club", lat=50.2, lon=8.2)))
    assert _chips(page) == ["Ben Rowing Club"]
    _set(page, _hass(_person("ben", "Ben Sample", state="home", lat=50.2, lon=8.2), me=dict(ME, state="Rowing Club", attributes=dict(ME["attributes"], latitude=50.1, longitude=8.1))))
    assert _chips(page) == ["Ben Home"]


def test_person_within_300_m_has_no_chip(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.0, lon=8.0 + 0.2 / 71.6)))
    assert _chips(page) == []


def test_unusable_people_have_no_chip(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(
        _person("nogps", "No Gps"), _person("nouser", "No User", uid=None, lat=50.5, lon=8.5),
        _person("unk", "Unk Known", state="unknown", lat=50.5, lon=8.5), _person("gone", "Gone Away", state="unavailable", lat=50.5, lon=8.5)))
    assert _chips(page) == []


def test_current_user_without_person_or_coordinates_has_no_chip(browser):
    page = _page(browser, PLAN)
    far = _person("ben", "Ben Sample", lat=50.5, lon=8.5)
    _set(page, _hass(far, me=None))
    assert _chips(page) == []
    _set(page, _hass(far, me=dict(ME, attributes={"friendly_name": "Ada Example", "user_id": "u-ada"})))
    assert _chips(page) == []
    _set(page, _hass(far))
    assert _chips(page) == ["Ben 66.0 km"]


def test_chip_follows_hass_updates(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.5, lon=8.5)))
    assert len(_chips(page)) == 1
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.0, lon=8.0)))
    assert _chips(page) == []


def test_tap_sets_destination_to_the_person_and_plans(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=destination]", "Dov Ziel"); page.press("input[name=destination]", "Tab")
    page.wait_for_timeout(900)
    page.evaluate("window.sentAll = []")
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.5, lon=8.5)))
    page.click(".person-chip")
    assert page.input_value("input[name=destination]") == "Ben"
    page.wait_for_timeout(1000)
    calls = page.evaluate("window.sentAll")
    assert calls and calls[-1]["destination"] == "person.ben"
