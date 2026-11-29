"""Short bike legs: a bike/walk toggle where the bike is not needed later; walking is a display change only."""
from test_gm_style import P, PLAN, _card, _leg, _leaflet_strokes, _option, _page, _texts, browser  # noqa: F401

PICK = ".legs li .modepick"


def _plan():
    # A: 151 s / 608 m bike, then a car that does not take the bike. B: the same before a train that does.
    # C: a 1000 s bike leg before a car. D: a bike-only trip.
    car = lambda start: _leg("car", 55, P[1], P[4], "Lenhartz", "Ziel", start, distance_m=40000, carries_bike=False)
    bike = lambda name, dur, start=600, **kw: _leg("bike", 3, P[0], P[1], "Start", "Lenhartz", start, distance_m=608, duration_s=dur, carries_bike=True, **kw)
    train = _leg("regional_rail", 40, P[1], P[4], "Lenhartz", "Ziel", 603, line="RE8", carries_bike=True)
    return dict(PLAN, options=[
        _option(0, "car_share", [bike("A", 151), car(603)], "A"),
        _option(1, "bike_transit", [bike("B", 151), train], "B"),
        _option(2, "car_share", [bike("C", 1000), car(617)], "C"),
        _option(3, "bike", [bike("D", 151)], "D"),
    ])


def test_toggle_only_where_the_bike_is_not_needed_later_and_the_ride_is_short(browser):
    page = _page(browser, _plan())
    assert page.locator(f".opt >> nth=0 >> {PICK}").count() == 1
    assert page.locator(f".opt >> nth=1 >> {PICK}").count() == 0  # the bike rides the train
    assert page.locator(f".opt >> nth=2 >> {PICK}").count() == 0  # 1000 s is not a short ride
    assert page.locator(f".opt >> nth=3 >> {PICK}").count() == 1  # a short bike-only trip
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert page.locator(".opt >> nth=0 >> .conn .modepick").count() == 1  # and in the timeline


def test_choosing_walk_updates_leg_times_total_lock_and_map_style(browser):
    page = _page(browser, _plan())
    assert _texts(page, ".opt >> nth=0 >> .times") == ["10:00 – 10:58"] and _texts(page, ".opt >> nth=0 >> .total") == ["58 min"]
    assert page.locator(".opt >> nth=0 >> .legs li svg[data-icon=bike-locked]").count() == 1
    assert _leaflet_strokes(page)[0][0] == "#2e9e5b"
    page.locator(f".opt >> nth=0 >> {PICK} .pick-walk").click()
    assert __import__("test_gm_style")._leg_texts(page, 0)[0] == "Walk 610 m · 9 min"
    assert _texts(page, ".opt >> nth=0 >> .times") == ["09:54 – 10:58"]  # the walk still ends when the car starts
    assert _texts(page, ".opt >> nth=0 >> .total") == ["1 h 4 min"]
    assert page.locator(".opt >> nth=0 >> svg[data-icon=bike-locked]").count() == 0
    assert page.locator(".opt >> nth=0 >> .chips .chip").first.get_attribute("class").split()[-1] == "walk"
    assert _texts(page, ".opt >> nth=0 >> .chips .chip")[0] == "9"
    assert _leaflet_strokes(page)[0][0] == "#757575"
    assert page.locator(".opt >> nth=0 >> .modepick").count() >= 1  # it can be switched back
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert "Walk 610 m · 9 min" in _texts(page, ".opt >> nth=0 >> .conn")[0]
    assert _texts(page, ".opt >> nth=0 >> .step .when")[0] == "09:54"
    page.locator(".opt >> nth=0 >> .conn .pick-bike").click()
    assert _texts(page, ".opt >> nth=0 >> .times") == ["10:00 – 10:58"] and page.locator(".opt >> nth=0 >> .legs li svg[data-icon=bike-locked]").count() == 1


def test_walking_a_single_bike_leg_moves_the_end_later(browser):
    page = _page(browser, _plan())
    assert _texts(page, ".opt >> nth=3 >> .times") == ["10:00 – 10:03"]
    page.locator(f".opt >> nth=3 >> {PICK} .pick-walk").click()
    assert _texts(page, ".opt >> nth=3 >> .times") == ["10:00 – 10:09"] and _texts(page, ".opt >> nth=3 >> .total") == ["9 min"]
