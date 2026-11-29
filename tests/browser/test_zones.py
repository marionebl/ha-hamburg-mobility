"""Home Assistant zones on the map (invented zones): a round icon marker at the zone centre, no extents; a tap opens the directions menu.
Zones also take part in the typeahead (from one character, no request)."""
import os

from test_book import _panel
from test_gm_style import PLAN, _page, browser  # noqa: F401

ZONES = [{"id": "zone.cafe", "name": "Cafe Muster", "lat": 53.58, "lon": 9.97, "icon": "mdi:coffee"},
         {"id": "zone.depot", "name": "Depot", "lat": 53.61, "lon": 10.02, "icon": "mdi:warehouse"},
         {"id": "zone.home", "name": "Home", "lat": 53.60, "lon": 9.99, "icon": "mdi:home"}]


def _states():
    st = lambda lat, lon, r, name, **kw: {"state": "zoning", "attributes": {"latitude": lat, "longitude": lon, "radius": r, "friendly_name": name, **kw}}
    return {"zone.cafe": st(53.58, 9.97, 250, "Cafe Muster", icon="mdi:coffee"), "zone.depot": st(53.61, 10.02, 80, "Depot"),
            "zone.quiet": st(53.5, 9.9, 40, "Quiet", passive=True), "sensor.not_a_zone": {"state": "1", "attributes": {"latitude": 1, "longitude": 2}}}


def _dots(page):
    return page.evaluate("[...document.querySelectorAll('.zone-dot')].map((e) => [e.dataset.zone, e.querySelector('ha-icon').getAttribute('icon'), e.title]).sort()")


def _send(page):
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")


def test_leaflet_draws_one_round_icon_marker_per_zone_and_no_extents(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    assert _dots(page) == [["zone.cafe", "mdi:coffee", "Cafe Muster"], ["zone.depot", "mdi:warehouse", "Depot"], ["zone.home", "mdi:home", "Home"]]
    assert page.evaluate("(() => { let n = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Circle) n++; }); return n; })()") == 0
    assert page.locator(".zone-label").count() == 0
    box = page.locator(".zone-dot").first.bounding_box()
    assert 26 <= box["width"] <= 30 and abs(box["width"] - box["height"]) < 1
    assert page.locator(".zone-dot").first.evaluate("e => getComputedStyle(e).borderRadius") in ("50%", "14px")
    col = lambda sel: page.locator(sel).evaluate("e => getComputedStyle(e).backgroundColor")
    assert col(".zone-dot.home") != col(".zone-dot[data-zone='zone.cafe']")
    page.evaluate("(z) => window.view.setZones(z.slice(0, 1))", ZONES)  # redrawn, not stacked
    assert page.locator(".zone-dot").count() == 1


def test_zone_without_icon_falls_back_to_the_map_marker_and_sits_below_the_pins(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", [{"id": "zone.x", "name": "X", "lat": 53.6, "lon": 9.99}])
    assert page.locator(".zone-dot ha-icon").get_attribute("icon") == "mdi:map-marker"
    z = page.evaluate("""() => { const o = {}; window.view.map.eachLayer((l) => { if (l.options && l.options.hmZone) o.zone = l.options.zIndexOffset; }); return o; }""")
    assert z["zone"] < 0  # below the start/destination pins (offset 0 or higher)


def test_tapping_a_zone_marker_offers_directions_with_the_entity_id(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    page.locator(".zone-dot[data-zone='zone.cafe']").click()
    assert page.eval_on_selector_all(".map-menu button", "els => els.map((e) => e.textContent)") == ["Directions from here", "Directions to here", "Add as stop"]
    page.get_by_role("button", name="Directions to here").click()
    assert page.input_value("input[name=destination]") == "Cafe Muster"
    _send(page)
    assert page.evaluate("window.sent.destination") == "zone.cafe"
    page.locator(".zone-dot[data-zone='zone.depot']").click()
    page.get_by_role("button", name="Directions from here").click()
    _send(page)
    assert page.evaluate("window.sent.origin") == "zone.depot" and page.input_value("input[name=origin]") == "Depot"
    page.locator(".zone-dot[data-zone='zone.depot']").click()
    page.get_by_role("button", name="Add as stop").click()
    assert page.locator(".stop-row input[name=stop]").input_value() == "Depot"


def test_google_draws_zone_markers_and_taps_open_the_menu(browser):
    page = _page(browser, PLAN, google=True)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    assert _dots(page) == [["zone.cafe", "mdi:coffee", "Cafe Muster"], ["zone.depot", "mdi:warehouse", "Depot"], ["zone.home", "mdi:home", "Home"]]
    assert page.evaluate("(window.__g.circles || []).length") == 0
    page.locator(".zone-dot[data-zone='zone.cafe']").click()
    page.get_by_role("button", name="Directions to here").click()
    _send(page)
    assert page.evaluate("window.sent.destination") == "zone.cafe"
    page.evaluate("(z) => window.view.setZones(z.slice(1))", ZONES)
    assert page.locator(".zone-dot").count() == 2


def test_the_panel_reads_zones_from_hass_states_including_passive_ones(browser):
    page = _panel(browser, plan=PLAN, states=_states())
    sel = "document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.zone-dot')"
    page.wait_for_function(f"{sel}.length === 3")
    got = page.evaluate(f"[...{sel}].map((e) => [e.dataset.zone, e.querySelector('ha-icon').getAttribute('icon')]).sort()")
    assert got == [["zone.cafe", "mdi:coffee"], ["zone.depot", "mdi:map-marker"], ["zone.quiet", "mdi:map-marker"]]  # passive zone kept, non-zone entity skipped; icon falls back
    page.evaluate("""() => { const el = document.querySelector('hamburg-mobility-panel'); const s = { ...el._hass.states }; delete s['zone.depot'];
      el.hass = { ...el._hass, states: s }; }""")
    page.wait_for_function(f"{sel}.length === 2")


def _type(page, name, text):
    page.fill(f"input[name={name}]", "")
    page.locator(f"input[name={name}]").press_sequentially(text)


def test_typeahead_shows_matching_zones_from_one_character_without_a_request(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", [dict(ZONES[0], name="Cafe", id="zone.cafe"), ZONES[1]])
    page.evaluate("window.suggestCalls = []")
    _type(page, "destination", "ca")
    page.wait_for_selector(".sugg-item")
    items = page.locator(".sugg-item")
    assert items.count() == 1 and "Cafe" in items.first.inner_text() and "Zone" in items.first.inner_text()
    assert items.first.locator("ha-icon").get_attribute("icon") == "mdi:coffee"
    page.wait_for_timeout(500)
    assert page.evaluate("window.suggestCalls.length") == 0
    _type(page, "destination", "é")  # accent- and case-insensitive: no zone has an e-accent, but "DEP" folds to Depot
    _type(page, "destination", "DEP")
    assert page.locator(".sugg-item").first.inner_text().startswith("Depot")


def test_typeahead_lists_zones_before_backend_suggestions_and_choosing_one_sets_the_entity(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", [dict(ZONES[0], name="Cafe", id="zone.cafe")])
    page.evaluate("window.suggestions = [{ label: 'Cafe Muster', secondary: 'Beispielweg 1, Hamburg', value: 'p1' }]; window.suggestCalls = []")
    _type(page, "destination", "caf")
    page.wait_for_function("window.suggestCalls.length >= 1")
    page.wait_for_function("document.querySelectorAll('.sugg-item').length > 1")
    texts = page.eval_on_selector_all(".sugg-item", "els => els.map((e) => e.innerText)")
    assert texts[0].startswith("Cafe") and "Zone" in texts[0] and "Zone" not in "".join(texts[1:])
    page.locator(".sugg-item").first.click()
    assert page.input_value("input[name=destination]") == "Cafe"
    _send(page)
    assert page.evaluate("window.sent.destination") == "zone.cafe"


def test_screenshot_zones_dark(browser):
    page = _page(browser, PLAN, dark=True)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    page.evaluate("window.view.map.setView([53.595, 9.995], 12)")
    page.locator(".zone-dot[data-zone='zone.cafe']").click()
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_zones.png")


def _zone_and_places(page):
    page.evaluate("(z) => window.view.setZones(z)", [dict(ZONES[0], name="Cafe", id="zone.cafe")])
    page.evaluate("window.suggestions = [{ label: 'Cafe Muster', secondary: 'Beispielweg 1, Hamburg', value: 'p1' }, { label: 'Cafe Probe', secondary: 'Probeweg 2, Hamburg', value: 'p2' }]; window.suggestCalls = []")
    _type(page, "destination", "caf")
    page.wait_for_function("document.querySelectorAll('.sugg-item').length === 3")


def test_zone_items_share_layout_and_typography_with_places_and_the_icon_sits_right(browser):
    page = _page(browser, PLAN)
    _zone_and_places(page)
    st = page.evaluate("""() => [...document.querySelectorAll('.sugg-item')].map((it) => { const m = it.querySelector('.s-main'), s = it.querySelector('.s-sec'), ic = it.querySelector('ha-icon');
      const cs = (e) => { const c = getComputedStyle(e); return [c.fontSize, c.fontWeight, c.color]; };
      return { left: m.getBoundingClientRect().left, main: cs(m), sec: cs(s), secText: s.textContent, icon: ic && ic.getBoundingClientRect().toJSON(), mainRight: m.getBoundingClientRect().right,
               item: it.getBoundingClientRect().toJSON(), padL: getComputedStyle(it).paddingLeft }; })""")
    zone, place = st[0], st[1]
    assert zone["secText"] == "Zone" and zone["left"] == place["left"] and zone["padL"] == place["padL"]
    assert zone["main"] == place["main"] and zone["sec"] == place["sec"]
    ic = zone["icon"]
    assert ic["left"] >= zone["mainRight"] and 16 <= ic["width"] <= 20 and st[1]["icon"] is None
    assert abs((ic["top"] + ic["height"] / 2) - (zone["item"]["top"] + zone["item"]["height"] / 2)) < 2  # vertically centred
    assert ic["right"] <= zone["item"]["right"] - 6


def test_screenshot_typeahead_zone_and_places_dark(browser):
    page = _page(browser, PLAN, dark=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); hm.style.setProperty('--divider-color', 'rgba(255,255,255,.3)'); }""")
    _zone_and_places(page)
    if os.environ.get("HM_SHOT_DIR"):
        page.locator("form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_typeahead_zone.png")


ALL_ZONES = [{"id": "zone.depot", "name": "Depot", "lat": 53.61, "lon": 10.02, "icon": "mdi:warehouse"},
             {"id": "zone.cafe", "name": "Cafe", "lat": 53.58, "lon": 9.97, "icon": "mdi:coffee"},
             {"id": "zone.home", "name": "Home", "lat": 53.60, "lon": 9.99, "icon": "mdi:home"}] + [
    {"id": f"zone.z{i}", "name": f"Zeta {i}", "lat": 53.5 + i / 100, "lon": 9.9, "icon": "mdi:map-marker"} for i in range(5)]


def test_focusing_an_empty_field_lists_all_zones_home_first_scrollable_without_a_request(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ALL_ZONES)
    page.evaluate("window.suggestCalls = []")
    page.click("input[name=destination]")
    page.wait_for_selector(".sugg-item")
    names = page.eval_on_selector_all(".sugg-item .s-main", "els => els.map((e) => e.textContent)")
    assert names == ["Home", "Cafe", "Depot"] + [f"Zeta {i}" for i in range(5)]  # Home first, then alphabetical
    box = page.locator(".sugg:not([hidden])").bounding_box()
    assert 150 <= box["height"] <= 260 and page.locator(".sugg:not([hidden])").evaluate("e => e.scrollHeight > e.clientHeight && getComputedStyle(e).overflowY === 'auto'")
    page.wait_for_timeout(500)
    assert page.evaluate("window.suggestCalls.length") == 0
    page.keyboard.press("ArrowDown"); page.keyboard.press("Enter")
    assert page.input_value("input[name=destination]") == "Home"  # arrows and Enter work as before
    page.fill("input[name=origin]", "")
    page.click("input[name=origin]"); page.wait_for_selector(".sugg-item")
    page.keyboard.press("Escape")
    assert page.locator(".sugg-item").count() == 0  # Esc closes


def test_typing_filters_the_zones_and_three_letters_append_place_results(browser):
    page = _page(browser, PLAN)
    page.evaluate("(z) => window.view.setZones(z)", ALL_ZONES)
    page.evaluate("window.suggestions = [{ label: 'Cafe Muster', secondary: 'Beispielweg 1, Hamburg', value: 'p1' }]; window.suggestCalls = []")
    page.click("input[name=destination]")
    page.locator("input[name=destination]").press_sequentially("c")
    assert page.eval_on_selector_all(".sugg-item .s-main", "els => els.map((e) => e.textContent)") == ["Cafe"]
    assert page.evaluate("window.suggestCalls.length") == 0
    page.locator("input[name=destination]").press_sequentially("af")
    page.wait_for_function("window.suggestCalls.length === 1 && document.querySelectorAll('.sugg-item').length === 2")
    assert page.eval_on_selector_all(".sugg-item .s-main", "els => els.map((e) => e.textContent)") == ["Cafe", "Cafe Muster"]
    page.fill("input[name=destination]", "")  # clearing offers all zones again
    page.wait_for_function("document.querySelectorAll('.sugg-item').length === 8")
