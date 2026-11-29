"""Home Assistant zones on the map (invented zones): circle with radius, label, a tap opens the directions menu."""
from test_book import _panel
from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401

ZONES = [{"id": "zone.cafe", "name": "Cafe Muster", "lat": 53.58, "lon": 9.97, "radius": 250},
         {"id": "zone.depot", "name": "Depot", "lat": 53.61, "lon": 10.02, "radius": 80}]


def _states():
    st = lambda lat, lon, r, name, **kw: {"state": "zoning", "attributes": {"latitude": lat, "longitude": lon, "radius": r, "friendly_name": name, **kw}}
    return {"zone.cafe": st(53.58, 9.97, 250, "Cafe Muster"), "zone.depot": st(53.61, 10.02, 80, "Depot", icon="mdi:warehouse"),
            "zone.quiet": st(53.5, 9.9, 40, "Quiet", passive=True), "sensor.not_a_zone": {"state": "1", "attributes": {"latitude": 1, "longitude": 2}}}


def _circles(page):
    return page.evaluate("""() => { const out = []; window.view.map.eachLayer((l) => { if (l instanceof L.Circle) out.push([l.options.hmZone, l.getRadius()]); }); return out.sort(); }""")


def test_leaflet_draws_each_zone_with_its_radius_and_label_below_the_routes(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    assert _circles(page) == [["zone.cafe", 250], ["zone.depot", 80]]
    assert page.locator(".zone-label").evaluate_all("els => els.map((e) => e.textContent).sort()") == ["Cafe Muster", "Depot"]
    z = page.evaluate("""() => { const p = [...document.querySelectorAll('.leaflet-pane')].map((e) => [e.className, getComputedStyle(e).zIndex]); return Object.fromEntries(p); }""")
    assert int(z["leaflet-pane leaflet-zones-pane"]) < int(z["leaflet-pane leaflet-overlay-pane"])
    page.evaluate("(z) => window.view.setZones(z.slice(0, 1))", ZONES)  # redrawn, not stacked
    assert _circles(page) == [["zone.cafe", 250]] and page.locator(".zone-label").count() == 1


def test_tapping_a_zone_label_offers_directions_with_the_entity_id(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    page.locator(".zone-label", has_text="Cafe Muster").click()
    assert page.eval_on_selector_all(".map-menu button", "els => els.map((e) => e.textContent)") == ["Directions from here", "Directions to here", "Add as stop"]
    page.get_by_role("button", name="Directions to here").click()
    assert page.input_value("input[name=destination]") == "Cafe Muster"
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")
    assert page.evaluate("window.sent.destination") == "zone.cafe"
    page.locator(".zone-label", has_text="Depot").click()
    page.get_by_role("button", name="Directions from here").click()
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")
    assert page.evaluate("window.sent.origin") == "zone.depot" and page.input_value("input[name=origin]") == "Depot"
    page.locator(".zone-label", has_text="Depot").click()
    page.get_by_role("button", name="Add as stop").click()
    assert page.locator(".stop-row input[name=stop]").input_value() == "Depot"


def test_tapping_the_circle_works_and_a_route_above_it_still_selects(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    page.evaluate("""() => { window.view.map.eachLayer((l) => { if (l instanceof L.Circle && l.options.hmZone === 'zone.depot')
        l.fire('click', { originalEvent: { clientX: 300, clientY: 300 } }); }); }""")
    assert page.locator(".map-menu").is_visible()
    page.keyboard.press("Escape")
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && !(l instanceof L.Circle) && ++k === 5)
        l._path.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); }""")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class") and page.locator(".map-menu").is_hidden()


def test_google_draws_zones_and_taps_open_the_menu(browser):
    page = _page(browser, PLAN, google=True)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    circles = page.evaluate("__g.circles.filter((c) => c.m).map((c) => [c.o.hmZone, c.o.radius, c.o.clickable, c.o.zIndex])")
    assert sorted(circles) == [["zone.cafe", 250, True, 0], ["zone.depot", 80, True, 0]]
    labels = page.evaluate("__g.markers.filter((m) => m.o.hmZoneLabel && m.m).map((m) => m.o.label.text).sort()")
    assert labels == ["Cafe Muster", "Depot"]
    page.evaluate("__g.markers.find((m) => m.o.hmZoneLabel === 'zone.cafe').h.click({ domEvent: { clientX: 300, clientY: 300 } })")
    page.get_by_role("button", name="Directions to here").click()
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")
    assert page.evaluate("window.sent.destination") == "zone.cafe"
    page.evaluate("__g.circles.find((c) => c.o.hmZone === 'zone.depot').h.click({ domEvent: { clientX: 320, clientY: 320 } })")
    assert page.locator(".map-menu").is_visible()
    page.evaluate("(z) => window.view.setZones(z.slice(1))", ZONES)
    assert page.evaluate("__g.circles.filter((c) => c.m).length") == 1


def test_the_panel_reads_zones_from_hass_states_and_skips_passive_ones(browser):
    page = _panel(browser, plan=PLAN, states=_states())
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.zone-label').length === 2")
    got = page.evaluate("""() => { const v = document.querySelector('hamburg-mobility-panel')._view; const out = [];
      v.map.eachLayer((l) => { if (l.options && l.options.hmZone) out.push([l.options.hmZone, l.getRadius()]); }); return out.sort(); }""")
    assert got == [["zone.cafe", 250], ["zone.depot", 80]]  # the passive zone and the non-zone entity are skipped
    labels = page.evaluate("[...document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.zone-label')].map((e) => e.textContent).sort()")
    assert labels == ["Cafe Muster", "Depot"]
    page.evaluate("""() => { const el = document.querySelector('hamburg-mobility-panel'); const s = { ...el._hass.states }; delete s['zone.depot'];
      el.hass = { ...el._hass, states: s }; }""")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.zone-label').length === 1")


def test_screenshot_zones_dark(browser):
    import os
    page = _page(browser, PLAN, dark=True)
    page.evaluate("(z) => window.view.setZones(z)", [dict(z, radius=z["radius"] * 40) for z in ZONES])
    page.evaluate("window.view.map.setView([53.595, 9.995], 12)")
    page.locator(".zone-label", has_text="Cafe Muster").click()
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_zones.png")
