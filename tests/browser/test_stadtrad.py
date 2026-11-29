"""StadtRAD rides are returned to a dock: no lock logic, labelled "StadtRAD"."""
from test_gm_style import LOCK_D, P, PLAN, _card, _leaflet_marks, _leg, _option, _page, _svg, _texts, browser  # noqa: F401


def _plan():
    sr = lambda start, frm, to: _leg("bike", 5, P[0], P[1], frm, to, start, distance_m=1300, bike_kind="stadtrad", carries_bike=False)
    legs = [
        _leg("walk", 4, P[0], P[0], "Start", "Dock A", 600, distance_m=300),
        sr(604, "Dock A", "Dock B"),
        _leg("walk", 3, P[1], P[1], "Dock B", "Bahnhof", 609, distance_m=200),
        _leg("u_bahn", 15, P[1], P[3], "Bahnhof", "Halt", 612, line="U1", route_color="0067b0", route_text_color="ffffff"),
        _leg("walk", 3, P[3], P[3], "Halt", "Dock C", 627, distance_m=200),
        sr(630, "Dock C", "Dock D"),
        _leg("walk", 4, P[4], P[4], "Dock D", "Ziel", 635, distance_m=300),
    ]
    return dict(PLAN, options=[_option(0, "stadtrad_transit", legs, "x")])


def test_stadtrad_rides_are_labelled_and_never_locked(browser):
    page = _page(browser, _plan())
    from test_gm_style import _leg_texts
    bullets = _leg_texts(page, 0)
    assert [b for b in bullets if b.startswith("StadtRAD")] == ["StadtRAD Dock A → Dock B · 5 min", "StadtRAD Dock C → Dock D · 5 min"]  # both stations, in order
    _card(page, 0).click(position={"x": 20, "y": 10})
    conn = " | ".join(_texts(page, ".opt >> nth=0 >> .conn"))
    assert "StadtRAD Dock A → Dock B · 5 min" in conn and "StadtRAD Dock C → Dock D · 5 min" in conn
    assert page.locator(".opt >> nth=0 >> .legs li .ltext[title*='1.3 km']").count() == 2  # distance moved to the tooltip
    card = page.locator(".opt").first.inner_text()
    assert "locked" not in card.lower() and "comes along" not in card.lower()
    assert page.locator(".opt svg[data-icon=bike-locked]").count() == 0
    assert page.locator(".opt .bikenote").count() == 0
    assert all(LOCK_D not in _svg(m["src"]) for m in _leaflet_marks(page)["change"])
    for chip in page.locator(".opt >> nth=0 >> .chips .chip.bike").all():
        assert chip.get_attribute("title") in (None, "StadtRAD")


RING = "M4 2h16a2 2 0 0 1 2 2"  # start of the StadtRAD tile icon
BIKE_D = "M15.5 5.5c1.1"


def test_stadtrad_has_its_own_icon_everywhere_and_the_own_bike_keeps_the_bike_icon(browser):
    page = _page(browser, _plan())
    assert page.locator(".opt >> nth=0 >> .legs li svg[data-icon=stadtrad]").count() == 2  # bullets
    assert page.locator(".opt >> nth=0 >> .chips svg[data-icon=stadtrad]").count() == 2  # chips
    assert page.locator(".opt >> nth=0 >> svg[data-icon=bike]").count() == 0
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert page.locator(".opt >> nth=0 >> .conn svg[data-icon=stadtrad]").count() == 2  # timeline
    # the map marker for walk -> StadtRAD shows the tile icon, not the bike
    markers = [_svg(m["src"]) for m in _leaflet_marks(page)["change"]]
    walk_to_sr = [m for m in markers if RING in m]
    assert walk_to_sr and all(m.count(RING) == 1 for m in walk_to_sr)


def test_own_bike_renders_the_plain_bike_icon_and_a_stadtrad_only_label_uses_the_tile(browser):
    own = _leg("bike", 20, P[0], P[4], "Start", "Ziel", 600, distance_m=5000, carries_bike=True)
    page = _page(browser, dict(PLAN, options=[_option(0, "bike", [own], "x")]))
    assert page.locator(".opt svg[data-icon=bike]").count() >= 1 and page.locator(".opt svg[data-icon=stadtrad]").count() == 0
    sr = _leg("bike", 20, P[0], P[4], "Dock A", "Dock B", 600, distance_m=5000, bike_kind="stadtrad", carries_bike=False)
    page = _page(browser, dict(PLAN, options=[_option(0, "stadtrad", [sr], "x")]))
    labels = [_svg(m["src"]) for m in _leaflet_marks(page)["change"]]
    assert len(labels) == 1 and RING in labels[0] and BIKE_D in labels[0]  # single-leg label with the tile icon
    assert page.locator(".opt svg[data-icon=stadtrad]").count() >= 1


def test_screenshots_stadtrad_and_locked_bike(browser):
    import os
    car = _leg("car", 30, P[1], P[4], "Lenhartz", "Ziel", 612, distance_m=40000, carries_bike=False)
    bike = _leg("bike", 10, P[0], P[1], "Start", "Lenhartz", 600, distance_m=2500, carries_bike=True)
    plan = _plan()
    plan["options"].append(_option(1, "car_share", [bike, car], "locked"))
    page = _page(browser, plan, dark=True)
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    if os.environ.get("HM_SHOT_DIR"):
        page.evaluate("document.querySelector('.side').scrollTo(0, 400)")
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_stadtrad_locked.png")
