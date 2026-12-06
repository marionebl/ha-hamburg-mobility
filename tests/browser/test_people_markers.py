"""Map markers for people with a position (person.* entities, mocked hass). Invented people and coordinates."""
from test_gm_style import PLAN, _page, browser  # noqa: F401
from test_person_shortcut import _hass, _person, _set


def _dots(page):
    return page.eval_on_selector_all(".person-dot", "els => els.map(e => e.innerText.trim() + '|' + e.title)")


def test_people_with_position_get_a_marker_including_me(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.5, lon=8.5), _person("nogps", "No Gps")))
    assert sorted(_dots(page)) == ["AE|Ada Example", "BS|Ben Sample"]


def test_unusable_people_get_no_marker_and_a_move_redraws(browser):
    page = _page(browser, PLAN)
    _set(page, _hass(_person("unk", "Unk Known", state="unknown", lat=50.5, lon=8.5), _person("ben", "Ben Sample", lat=50.5, lon=8.5)))
    assert sorted(_dots(page)) == ["AE|Ada Example", "BS|Ben Sample"]
    _set(page, _hass(_person("ben", "Ben Sample", lat=50.6, lon=8.6), _person("unk", "Unk Known", state="unknown", lat=50.5, lon=8.5)))
    assert page.eval_on_selector_all(".person-dot", "els => els.length") == 2
