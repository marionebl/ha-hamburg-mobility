"""Click the map to set start or destination (Leaflet and the Google stub)."""
from test_gm_style import PLAN, _page, browser  # noqa: F401


def _leaflet_pins(page):
    return page.evaluate("""() => { const out = []; window.view.map.eachLayer((l) => {
        if (l.options && l.options.hmPin) out.push({ kind: l.options.hmPin, at: [l.getLatLng().lat, l.getLatLng().lng] }); }); return out; }""")


def _sent(page):
    page.evaluate("window.sent = null")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def _choose(page, x, y, name):
    page.mouse.click(x, y)
    page.get_by_role("button", name=name).click()
    page.wait_for_selector(".leaflet-popup", state="detached")


def test_leaflet_click_opens_popup_and_destination_here_fills_the_destination(browser):
    page = _page(browser, PLAN)
    at = page.evaluate("(() => { const p = window.view.map.containerPointToLatLng([150, 150]); return [p.lat, p.lng]; })()")
    page.mouse.click(150, 150)
    assert page.locator(".leaflet-popup button").count() == 2
    page.get_by_role("button", name="Destination here").click()
    want = f"{at[0]:.5f},{at[1]:.5f}"
    assert page.input_value("input[name=destination]") == "Map point"
    page.wait_for_selector(".leaflet-popup", state="detached")  # closes (after Leaflet's fade)
    assert _sent(page)["destination"] == want
    pins = _leaflet_pins(page)
    assert [p["kind"] for p in pins] == ["end"]
    # a second choice replaces the pin of that kind; start is independent
    _choose(page, 200, 300, "Destination here")
    assert [p["kind"] for p in _leaflet_pins(page)] == ["end"]  # replaced, not added
    _choose(page, 220, 330, "Start here")
    kinds = sorted(p["kind"] for p in _leaflet_pins(page))
    assert kinds == ["end", "start"]
    assert page.input_value("input[name=origin]") == "Map point"
    assert "," in _sent(page)["origin"]
    # typing clears the pin and the stored coordinates
    page.fill("input[name=destination]", "Blankenese")
    assert [p["kind"] for p in _leaflet_pins(page)] == ["start"]
    assert _sent(page)["destination"] == "Blankenese"


def test_clicking_a_route_selects_it_and_opens_no_popup(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && ++k === 5)
        l._path.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); }""")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class")
    assert page.locator(".leaflet-popup").count() == 0


def test_google_click_opens_popup_and_pins_are_replaced(browser):
    page = _page(browser, PLAN, google=True)
    click = lambda lat, lon: page.evaluate("(a) => __g.map.h.click({ latLng: { lat: () => a[0], lng: () => a[1] } })", [lat, lon])
    click(53.61234567, 9.98765432)
    assert page.evaluate("__g.infoContent && __g.infoContent.querySelectorAll('button').length") == 2
    page.evaluate("__g.infoContent.querySelectorAll('button')[1].click()")  # Destination here
    assert page.input_value("input[name=destination]") == "Map point"
    assert _sent(page)["destination"] == "53.61235,9.98765"
    pins = lambda: page.evaluate("__g.markers.filter((m) => m.o.hmPin && m.m).map((m) => m.o.hmPin)")
    assert pins() == ["end"]
    click(53.7, 9.9)
    page.evaluate("__g.infoContent.querySelectorAll('button')[1].click()")
    assert pins() == ["end"] and page.evaluate("__g.markers.filter((m) => m.o.hmPin === 'end').length") == 2  # the old one is removed from the map
    click(53.6, 9.95)
    page.evaluate("__g.infoContent.querySelectorAll('button')[0].click()")  # Start here
    assert sorted(pins()) == ["end", "start"]
    assert page.evaluate("__g.closed") is True


def test_google_route_click_still_selects(browser):
    page = _page(browser, PLAN, google=True)
    page.evaluate("__g.lines[4].h.click()")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class")
    assert page.evaluate("!__g.infoContent")
