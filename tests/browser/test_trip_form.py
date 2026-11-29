"""Trip form: stacked full-width inputs, swap, typeahead, stops; stay legs; cargo bike icon."""
import os

from test_gm_style import DATA, P, PLAN, _leg, _option, _page, _texts, browser  # noqa: F401

ITEMS = [{"label": "Cafe Muster", "secondary": "Beispielweg 1, Hamburg", "value": "place:abc"},
         {"label": "Cafe Probe", "secondary": "Probeweg 2, Hamburg", "value": "place:def"}]


def _sent(page):
    page.evaluate("window.sent = null")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def _type(page, sel, text, items=ITEMS):
    page.evaluate("(items) => { window.suggestions = items; }", items)
    page.click(sel)
    page.keyboard.type(text, delay=20)


def test_inputs_are_stacked_and_full_width(browser):
    page = _page(browser, PLAN)
    f, t = page.locator("input[name=origin]").bounding_box(), page.locator("input[name=destination]").bounding_box()
    side = page.locator("form.trip").bounding_box()
    assert f["y"] + f["height"] <= t["y"] and abs(f["x"] - t["x"]) < 1 and abs(f["width"] - t["width"]) < 1
    assert f["width"] >= side["width"] - 2
    assert page.locator("button.swap").get_attribute("title") == "Swap start and destination"
    s = page.locator("button.swap").bounding_box()
    assert f["y"] + f["height"] - 1 <= s["y"] + s["height"] and s["y"] <= t["y"]  # between the two fields


def test_swap_exchanges_text_values_and_pins(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=origin]", "Hauptbahnhof")
    page.click(".fld:has(input[name=destination]) button.pin-btn")
    page.mouse.click(150, 150)
    pins = lambda: page.evaluate("""() => { const o = {}; window.view.map.eachLayer((l) => { if (l.options && l.options.hmPin) o[l.options.hmPin] = [l.getLatLng().lat, l.getLatLng().lng]; }); return o; }""")
    before = pins()
    page.evaluate("window.calls = 0; window.sentAll = []")
    page.click("button.swap")
    assert page.input_value("input[name=origin]") == "Map point" and page.input_value("input[name=destination]") == "Hauptbahnhof"
    after = pins()
    assert list(after) == ["start"] and [round(v, 5) for v in after["start"]] == [round(v, 5) for v in before["end"]]  # the pin changed sides, green now marks the start
    data = _sent(page)
    assert data["origin"] == f"{before['end'][0]:.5f},{before['end'][1]:.5f}" and data["destination"] == "Hauptbahnhof"
    assert page.evaluate("window.sentAll.length") == 1  # swapping alone planned nothing


def test_typeahead_needs_three_chars_debounces_and_shows_label_and_secondary(browser):
    page = _page(browser, PLAN)
    _type(page, "input[name=destination]", "ca")
    page.wait_for_timeout(500)
    assert page.evaluate("(window.suggestCalls || []).length") == 0 and page.locator(".sugg-item").count() == 0
    page.keyboard.type("fe", delay=20)
    page.wait_for_selector(".sugg-item")
    assert page.evaluate("window.suggestCalls.length") == 1 and page.evaluate("window.suggestCalls[0][0]") == "cafe"
    assert page.evaluate("window.suggestCalls[0][1]").__len__() > 8  # a session token
    texts = page.locator(".sugg-item").evaluate_all("els => els.map((e) => e.innerText.replace(/\\s+/g, ' ').trim())")
    assert texts == ["Cafe Muster Beispielweg 1, Hamburg", "Cafe Probe Probeweg 2, Hamburg"]
    box, inp = page.locator(".fld:has(input[name=destination]) .sugg").bounding_box(), page.locator("input[name=destination]").bounding_box()
    assert abs(box["width"] - inp["width"]) < 2


def test_keyboard_selects_and_sends_the_value_but_shows_the_label(browser):
    page = _page(browser, PLAN)
    _type(page, "input[name=destination]", "cafe")
    page.wait_for_selector(".sugg-item")
    page.keyboard.press("ArrowDown"); page.keyboard.press("ArrowDown"); page.keyboard.press("ArrowUp")
    assert "on" in page.locator(".sugg-item").nth(0).get_attribute("class")
    page.keyboard.press("Enter")
    assert page.input_value("input[name=destination]") == "Cafe Muster" and page.locator(".sugg-item").count() == 0
    assert _sent(page)["destination"] == "place:abc"
    page.fill("input[name=destination]", "Cafe Mus")  # typing again clears the value
    page.evaluate("window.suggestions = []")
    assert _sent(page)["destination"] == "Cafe Mus"


def test_click_selects_and_escape_closes(browser):
    page = _page(browser, PLAN)
    _type(page, "input[name=destination]", "cafe")
    page.wait_for_selector(".sugg-item")
    page.keyboard.press("Escape")
    assert page.locator(".sugg-item").count() == 0
    page.fill("input[name=origin]", "")
    _type(page, "input[name=origin]", "cafe")
    page.wait_for_selector(".sugg-item")
    page.locator(".sugg-item").nth(1).click()
    assert page.input_value("input[name=origin]") == "Cafe Probe" and _sent(page)["origin"] == "place:def"


def test_stops_add_remove_max_two_and_sent_with_stay(browser):
    page = _page(browser, PLAN)
    assert page.locator(".stop-row").count() == 0
    page.click("button.add-stop")
    page.click("button.add-stop")
    assert page.locator(".stop-row").count() == 2 and page.locator("button.add-stop").is_hidden()
    f, s0, s1, t = (page.locator(x).bounding_box() for x in ("input[name=origin]", ".stop-row >> nth=0", ".stop-row >> nth=1", "input[name=destination]"))
    assert f["y"] < s0["y"] < s1["y"] < t["y"]
    assert page.locator(".stop-row >> nth=0 >> input[name=stop]").bounding_box()["width"] >= f["width"] - 1  # full width
    page.fill("input[name=destination]", "Blankenese")
    page.fill(".stop-row >> nth=0 >> input[name=stop]", "Altona")
    page.fill(".stop-row >> nth=0 >> input.stay", "30")
    page.fill(".stop-row >> nth=1 >> input[name=stop]", "Eppendorf")
    data = _sent(page)
    assert data["via"] == ["Altona", "Eppendorf"] and data["stay_min"] == [30, 0]
    page.click(".stop-row >> nth=0 >> button.stop-remove")
    assert page.locator(".stop-row").count() == 1 and page.locator("button.add-stop").is_visible()
    data = _sent(page)
    assert data["via"] == ["Eppendorf"] and data["stay_min"] == [0]
    page.click(".stop-row >> nth=0 >> button.stop-remove")
    data = _sent(page)
    assert "via" not in data and "stay_min" not in data


def test_stops_pick_on_map_and_survive_the_saved_form_state(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { const m = {}; Object.defineProperty(window, "localStorage", { configurable: true,
      value: { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; } } }); }""")
    page.fill("input[name=destination]", "Blankenese")
    page.click("button.add-stop")
    page.click(".stop-row button.pin-btn")
    assert "set the stop" in page.locator(".pick-banner").inner_text()
    page.mouse.click(150, 150)
    assert page.input_value("input[name=stop]") == "Map point" and "," in _sent(page)["via"][0]
    page.fill(".stop-row input.stay", "20")
    saved = page.evaluate("JSON.parse(localStorage.getItem('hamburg_mobility.trip_form')).fields.stops")
    assert len(saved) == 1 and saved[0]["t"] == "Map point" and saved[0]["stay"] == 20
    page.evaluate("""() => { const host = document.createElement('div'); host.id = 'second'; document.body.append(host);
      HmMap.mount(host, window.L, { planTrip: async () => ({}) }); }""")
    assert page.locator("#second .stop-row").count() == 1 and page.locator("#second input.stay").input_value() == "20"
    assert page.locator("#second input[name=destination]").input_value() == "Blankenese"


def _stay_plan():
    stay = _leg("walk", 30, P[1], P[1], "Altona", "Altona", 620)
    stay.update(category="stay", mode="STAY", line=None)
    opt = _option(0, "transit", [_leg("u_bahn", 20, P[0], P[1], "Start", "Altona", 600, line="U1", route_color="0067b0", route_text_color="ffffff"), stay,
                                 _leg("bus", 25, P[1], P[4], "Altona", "Ziel", 650, line="192")], "x")
    return dict(PLAN, options=[opt])


def test_stay_leg_renders_as_stop_with_a_pause_icon(browser):
    page = _page(browser, _stay_plan())
    page.locator(".opt").first.click(position={"x": 20, "y": 10})
    assert any(t.startswith("Stop at Altona") and "30 min" in t for t in _texts(page, ".legs li"))
    assert page.locator(".legs li svg[data-icon=stay]").count() == 1
    assert "Stop at Altona · 30 min" in page.locator(".steps").inner_text().replace("\n", " ")
    assert page.locator(".chips .chip.stay").count() == 1
    short = _stay_plan()
    short["options"][0]["legs"][1]["duration_s"] = 0
    page = _page(browser, short)
    assert page.locator(".chips .chip.stay").count() == 0  # no chip for a stay under a minute


def _cargo_plan(carries_bike):
    bike = _leg("bike", 20, P[0], P[3], "Start", "Hbf", 600, distance_m=5000, bike_kind="cargo_bike")
    ride = _leg("regional_rail", 40, P[3], P[4], "Hbf", "Ziel", 625, line="RE8", route_color="a3d9f0", route_text_color="000000", carries_bike=carries_bike)
    return dict(PLAN, options=[_option(0, "bike_transit", [bike, ride], "x")])


def test_cargo_bike_has_its_own_icon_and_a_locked_variant(browser):
    page = _page(browser, _cargo_plan(True))
    assert page.locator(".opt .chips svg[data-icon=cargo-bike]").count() == 1 and page.locator("svg[data-icon=bike]").count() == 0
    page = _page(browser, _cargo_plan(False))
    assert page.locator(".opt .chips svg[data-icon=cargo-bike-locked]").count() == 1
    own = _cargo_plan(True)
    own["options"][0]["legs"][0]["bike_kind"] = None
    page = _page(browser, own)
    assert page.locator("svg[data-icon=bike]").count() >= 1 and page.locator("svg[data-icon^=cargo]").count() == 0
    markup = lambda p, sel: p.eval_on_selector(sel, "e => e.innerHTML")
    p1 = _page(browser, _cargo_plan(True))
    assert markup(p1, ".opt .chips svg[data-icon=cargo-bike]") != markup(page, "svg[data-icon=bike]")


def test_screenshot_form_and_cargo(browser):
    page = _page(browser, _cargo_plan(False), dark=True)
    page.click("button.add-stop")
    page.evaluate("(items) => { window.suggestions = items; }", ITEMS)
    page.click("input[name=destination]")
    page.keyboard.type("cafe", delay=20)
    page.wait_for_selector(".sugg-item")
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_typeahead.png")
    page.keyboard.press("Escape")
    page.locator(".opt").first.click(position={"x": 20, "y": 10})
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_trip_form.png")
