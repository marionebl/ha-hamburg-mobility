"""Card text: no stray null, long legs in hours, booking dates on other days."""
import pytest

from test_book import AVAIL, _panel, _plan, _q
from test_gm_style import P, PLAN, _leg, _option, browser  # noqa: F401


@pytest.mark.parametrize("availability", [dict(AVAIL), {"checked": False, "reason": "x"}])
def test_book_row_never_prints_null(browser, availability):
    page = _panel(browser, availability=availability)
    text = _q(page, ".opt >> nth=1").inner_text()
    for bad in ("null", "undefined", "[object"):
        assert bad not in text
    if availability["checked"]:
        assert _q(page, "button.book").inner_text() == "Book" and "null" not in _q(page, ".book-row").inner_text()


def _long_plan():
    car = _leg("car", 490, P[1], P[4], "Station", "Munich", 601, distance_m=792200)
    bike = _leg("bike", 20, P[0], P[1], "Start", "Station", 580, distance_m=1300)
    return dict(PLAN, options=[_option(2, "car_share", [bike, car], "Cambio")])


def test_long_leg_reads_in_hours_in_bullets_chips_and_timeline(browser):
    page = _panel(browser, plan=_long_plan())
    card = _q(page, ".opt")
    card.click(position={"x": 20, "y": 10})
    text = card.inner_text()
    assert "490" not in card.text_content() and text.count("8 h 10 min") >= 1  # timeline
    assert "8 h 10 min" in _q(page, ".opt .legs").text_content()  # bullets (hidden while the card is open)
    assert "8 h 10" in _q(page, ".opt .chips").inner_text() and "min" not in _q(page, ".opt .chips").inner_text()
    assert "20 min" in text


def test_booking_end_on_a_later_day_shows_the_date(browser):
    plan = _plan(dict(AVAIL, end="2026-12-06T08:15:00+01:00"))
    plan["cambio_return_at"] = "2026-12-06T08:15:00+01:00"
    page = _panel(browser, plan=plan)
    assert "Cambio booking until Sun 06.12. 08:15" in _q(page, ".opt >> nth=1").inner_text()
    _q(page, "button.book").click()
    assert "10:15–Sun 06.12. 08:15" in _q(page, ".confirm-book").inner_text()
    same = _panel(browser, plan=dict(_plan(dict(AVAIL)), cambio_return_at="2026-12-05T18:00:00+01:00"))
    assert "Cambio booking until 18:00" in _q(same, ".opt >> nth=1").inner_text()
