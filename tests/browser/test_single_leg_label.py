"""A single-leg journey gets a label in the route colour with the white mode icon, at the route's midpoint."""
from urllib.parse import unquote

from test_gm_style import P, PLAN, _card, _leg, _leaflet_marks, _option, _page, _svg, browser  # noqa: F401

BIKE_D = "M15.5 5.5c1.1"
LINE = [[53.58, 9.97], [53.582, 9.98], [53.60, 10.07]]  # collinear, uneven spacing


def _plan():
    bike = _leg("bike", 20, P[0], P[4], "Start", "Ziel", 600, distance_m=9000, geometry=LINE)
    short = _leg("walk", 1, P[0], P[0], "Start", "X", 600, distance_m=50)
    two = [_leg("bike", 10, P[0], P[1], "Start", "Hbf", 600, carries_bike=True), _leg("regional_rail", 30, P[1], P[4], "Hbf", "Ziel", 610, line="RE8", carries_bike=True)]
    return dict(PLAN, options=[_option(0, "bike", [short, bike], "bike only"), _option(1, "bike_transit", two, "two legs")])


def test_bike_only_option_gets_one_label_at_the_route_midpoint(browser):
    page = _page(browser, _plan())
    marks = _leaflet_marks(page)
    assert len(marks["change"]) == 1  # the 1 min walk does not count as a leg
    svg = _svg(marks["change"][0]["src"])
    assert svg.count("<path") == 1 and BIKE_D in svg and 'fill="#2e9e5b"' in svg
    lat, lon = marks["change"][0]["at"]
    assert abs(lat - (LINE[0][0] + LINE[2][0]) / 2) < 1e-6 and abs(lon - (LINE[0][1] + LINE[2][1]) / 2) < 1e-6
    chip = page.locator(".opt >> nth=0 >> .chips .chip.bike").evaluate("e => getComputedStyle(e).color")
    assert chip == "rgb(46, 158, 91)"


def test_multi_leg_option_has_no_label_and_the_label_follows_the_selection(browser):
    page = _page(browser, _plan())
    _card(page, 1).click(position={"x": 20, "y": 10})
    marks = _leaflet_marks(page)
    assert len(marks["change"]) == 1 and "fill=\"#2e9e5b\"" not in _svg(marks["change"][0]["src"])  # only the bike -> train change
    assert page.locator(".opt >> nth=1 >> .chips .chip.bike").evaluate("e => getComputedStyle(e).color") != "rgb(46, 158, 91)"
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert len(_leaflet_marks(page)["change"]) == 1 and BIKE_D in _svg(_leaflet_marks(page)["change"][0]["src"])


def test_google_label(browser):
    page = _page(browser, _plan(), google=True)
    urls = lambda: page.evaluate("__g.markers.filter((m) => m.o.visible && m.o.icon && m.o.icon.url).map((m) => m.o.icon.url)")
    u = urls()
    assert len(u) == 1 and BIKE_D in unquote(u[0].split(",", 1)[1])
    page.evaluate("__g.lines[2].h.click()")  # grey route of option 1 selects it
    assert len(urls()) == 1 and "#2e9e5b" not in unquote(urls()[0])


def test_screenshot_bike_only_selected(browser):
    import os
    page = _page(browser, _plan(), dark=True)
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_bike_only.png")
