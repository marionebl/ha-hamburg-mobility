"""Choose on map: a pin button in From/To starts pick mode, the next map click sets that field (Leaflet and the Google stub)."""
from test_gm_style import PLAN, _page, browser  # noqa: F401


def _leaflet_pins(page):
    return page.evaluate("""() => { const out = []; window.view.map.eachLayer((l) => {
        if (l.options && l.options.hmPin) out.push({ kind: l.options.hmPin, at: [l.getLatLng().lat, l.getLatLng().lng] }); }); return out; }""")


def _sent(page):
    page.evaluate("window.sent = null")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def _cursor(page):
    return page.evaluate("getComputedStyle(document.querySelector('.map')).cursor")


def test_both_inputs_have_a_pin_button_inside_the_right_end(browser):
    page = _page(browser, PLAN)
    for name in ("origin", "destination"):
        btn = page.locator(f".fld:has(input[name={name}]) button.pin-btn")
        assert btn.count() == 1 and btn.get_attribute("title") == "Choose on map"
        b, i = btn.bounding_box(), page.locator(f"input[name={name}]").bounding_box()
        assert i["x"] < b["x"] and b["x"] + b["width"] <= i["x"] + i["width"] + 1 and i["y"] <= b["y"] and b["y"] + b["height"] <= i["y"] + i["height"] + 1


def test_leaflet_pick_mode_banner_crosshair_and_the_next_click_fills_the_field(browser):
    page = _page(browser, PLAN)
    assert page.locator(".pick-banner").is_hidden() and _cursor(page) != "crosshair"
    page.mouse.click(150, 150)  # outside pick mode a map click does nothing
    assert page.locator(".leaflet-popup").count() == 0 and page.input_value("input[name=destination]") == ""
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    assert page.locator(".pick-banner").inner_text().startswith("Click the map to set the destination") and _cursor(page) == "crosshair"
    at = page.evaluate("(() => { const p = window.view.map.containerPointToLatLng([150, 150]); return [p.lat, p.lng]; })()")
    page.mouse.click(150, 150)
    assert page.input_value("input[name=destination]") == "Map point"
    assert page.locator(".pick-banner").is_hidden() and _cursor(page) != "crosshair"
    assert _sent(page)["destination"] == f"{at[0]:.5f},{at[1]:.5f}"
    assert [p["kind"] for p in _leaflet_pins(page)] == ["end"]
    page.click(".fld:has(input[name=origin]) button.pin-btn")
    assert "set the start" in page.locator(".pick-banner").inner_text()
    page.mouse.click(220, 330)
    assert sorted(p["kind"] for p in _leaflet_pins(page)) == ["end", "start"] and page.input_value("input[name=origin]") == "Map point"
    page.mouse.click(300, 300)  # not picking any more
    assert page.input_value("input[name=origin]") == "Map point" and len(_leaflet_pins(page)) == 2


def test_escape_and_cancel_leave_pick_mode_without_a_change(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=destination]", "Blankenese")
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    page.keyboard.press("Escape")
    assert page.locator(".pick-banner").is_hidden() and _cursor(page) != "crosshair"
    page.mouse.click(150, 150)
    assert page.input_value("input[name=destination]") == "Blankenese" and _leaflet_pins(page) == []
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    page.click(".pick-banner button.pick-cancel")
    page.mouse.click(150, 150)
    assert page.locator(".pick-banner").is_hidden() and page.input_value("input[name=destination]") == "Blankenese"


def test_picking_on_a_route_places_the_point_and_does_not_select(browser):
    page = _page(browser, PLAN)
    before = page.evaluate("[...document.querySelectorAll('.opt')].map((e) => e.classList.contains('sel'))")
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && ++k === 5)
        l.fire("click", { latlng: l.getLatLngs()[0] }); }); }""")
    assert page.input_value("input[name=destination]") == "Map point"
    assert page.evaluate("[...document.querySelectorAll('.opt')].map((e) => e.classList.contains('sel'))") == before


def test_clicking_a_route_outside_pick_mode_selects_it(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && ++k === 5)
        l._path.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); }""")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class")


def test_typing_clears_the_picked_point_and_its_pin(browser):
    page = _page(browser, PLAN)
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    page.mouse.click(150, 150)
    page.fill("input[name=destination]", "Blankenese")
    assert _leaflet_pins(page) == [] and _sent(page)["destination"] == "Blankenese"


def test_google_pick_mode_sets_the_field_and_routes_place_points(browser):
    page = _page(browser, PLAN, google=True)
    click = lambda lat, lon: page.evaluate("(a) => __g.map.h.click({ latLng: { lat: () => a[0], lng: () => a[1] } })", [lat, lon])
    click(53.61, 9.98)  # not picking
    assert page.input_value("input[name=destination]") == ""
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    assert page.evaluate("__g.map.o && __g.map.o.draggableCursor") in (None, "crosshair") and _cursor(page) == "crosshair"
    click(53.61234567, 9.98765432)
    assert page.input_value("input[name=destination]") == "Map point" and _sent(page)["destination"] == "53.61235,9.98765"
    pins = lambda: page.evaluate("__g.markers.filter((m) => m.o.hmPin && m.m).map((m) => m.o.hmPin)")
    assert pins() == ["end"]
    page.click(".fld:has(input[name=origin]) button.pin-btn")
    page.evaluate("__g.lines[4].h.click({ latLng: { lat: () => 53.7, lng: () => 9.9 } })")  # a route: places the point
    assert sorted(pins()) == ["end", "start"] and page.input_value("input[name=origin]") == "Map point"
    assert not any("sel" in c for c in page.evaluate("[...document.querySelectorAll('.opt.sel')].map((e) => e.className)")[1:])


def test_google_route_click_outside_pick_mode_still_selects(browser):
    page = _page(browser, PLAN, google=True)
    page.evaluate("__g.lines[4].h.click()")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class")
