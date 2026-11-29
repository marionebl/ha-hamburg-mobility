"""A leg is one row: icon, text, duration. A long stop name is cut with an ellipsis, never wrapped."""
import os

from test_gm_style import P, PLAN, _card, _leg, _option, _page, browser  # noqa: F401

LONG = "U Kellinghusenstraße / Loogeplatz"


def _plan():
    sr = lambda frm, to, start: _leg("bike", 5, P[0], P[1], frm, to, start, distance_m=1300, bike_kind="stadtrad", carries_bike=False)
    return dict(PLAN, options=[_option(0, "stadtrad", [sr("Dock A", LONG, 600), sr(LONG, "Dock B", 606), sr("Dock X", "Dock Y", 612)], "x")])


def _row(page, i):
    return page.locator(".opt >> nth=0 >> .legs li .lrow").nth(i)


def test_long_stop_name_keeps_the_leg_on_one_line_at_phone_width(browser):
    page = _page(browser, _plan(), size="mobile")
    long_row, short_row = _row(page, 0), _row(page, 2)
    assert long_row.bounding_box()["height"] == short_row.bounding_box()["height"]  # one line either way
    icon = long_row.locator("svg").first.bounding_box()
    dur = long_row.locator(".ldur")
    box = dur.bounding_box()
    assert dur.is_visible() and dur.inner_text() == "5 min"
    assert abs((box["y"] + box["height"] / 2) - (icon["y"] + icon["height"] / 2)) < 6  # same line as the icon
    text = long_row.locator(".ltext")
    assert text.evaluate("e => e.scrollWidth > e.clientWidth")  # it is cut, not wrapped
    assert LONG in text.get_attribute("title") and text.inner_text().startswith("StadtRAD Dock A")
    assert text.evaluate("e => getComputedStyle(e).textOverflow") == "ellipsis"
    # the duration sits at the right edge of the row
    row_box = long_row.bounding_box()
    assert row_box["x"] + row_box["width"] - (box["x"] + box["width"]) < 4


def test_timeline_place_names_are_cut_too(browser):
    page = _page(browser, _plan(), size="mobile")
    _card(page, 0).click(position={"x": 20, "y": 10})
    where = page.locator(".opt >> nth=0 >> .step .where")
    heights = where.evaluate_all("els => els.map((e) => e.getBoundingClientRect().height)")
    assert len(set(heights)) == 1  # every place is one line
    assert any(LONG in t for t in where.evaluate_all("els => els.map((e) => e.title)"))


def test_screenshot_phone_long_name(browser):
    page = _page(browser, _plan(), size="mobile", dark=True)
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    page.locator(".opt").first.scroll_into_view_if_needed()
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_phone_rows.png")


def test_every_leg_has_a_navigate_link_for_google_maps(browser):
    from urllib.parse import parse_qs, urlparse
    car = _leg("car", 20, P[0], P[1], "Start", "Station", 600, distance_m=9000)
    bus = _leg("u_bahn", 12, P[1], P[2], "Station", "Halt", 620, line="U1")
    walk = _leg("walk", 5, P[2], P[3], "Halt", "Ziel", 632)
    page = _page(browser, dict(PLAN, options=[_option(0, "car_share", [car, bus, walk], "x")]))
    page.locator(".opt >> nth=0").click(position={"x": 20, "y": 10})
    links = page.locator(".opt >> nth=0 >> .steps a.nav-leg")
    assert links.count() == 3
    q = [parse_qs(urlparse(links.nth(i).get_attribute("href")).query) for i in range(3)]
    assert q[0]["travelmode"] == ["driving"] and q[0]["dir_action"] == ["navigate"]
    assert q[0]["origin"] == [f"{P[0][0]},{P[0][1]}"] and q[0]["destination"] == [f"{P[1][0]},{P[1][1]}"] and "key" not in q[0]
    assert q[1]["travelmode"] == ["transit"] and "dir_action" not in q[1]
    assert q[2]["travelmode"] == ["walking"] and q[2]["dir_action"] == ["navigate"]
    assert links.nth(0).get_attribute("target") == "_blank" and "noopener" in links.nth(0).get_attribute("rel")
    assert links.nth(0).get_attribute("href").startswith("https://www.google.com/maps/dir/?api=1&")
