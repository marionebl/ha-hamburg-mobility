"""Right-click or long-press on the map: directions from/to here, add as stop (Leaflet and the Google stub)."""
from test_gm_style import PLAN, _page, browser  # noqa: F401


def _pins(page):
    return page.evaluate("""() => { const out = []; window.view.map.eachLayer((l) => {
        if (l.options && l.options.hmPin) out.push(l.options.hmPin); }); return out.sort(); }""")


def _items(page):
    return page.eval_on_selector_all(".map-menu button", "els => els.map((e) => e.textContent)")


def _contextmenu(page, x=300, y=300):
    page.evaluate("""([x, y]) => { const el = document.querySelector('.map');
      el.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 2 })); }""", [x, y])


def _sent(page):
    page.evaluate("window.sent = null")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def test_no_pin_buttons_banner_or_crosshair_remain(browser):
    page = _page(browser, PLAN)
    page.click("button.add-stop")
    assert page.locator(".trip button.pin-btn").count() == 0 and page.locator(".pick-banner").count() == 0
    assert page.evaluate("getComputedStyle(document.querySelector('.map')).cursor") != "crosshair"


def test_plain_click_opens_nothing_and_a_context_menu_has_the_three_items(browser):
    page = _page(browser, PLAN)
    page.mouse.click(150, 150)
    assert page.locator(".map-menu").is_hidden() and page.input_value("input[name=destination]") == ""
    _contextmenu(page)
    assert _items(page) == ["Directions from here", "Directions to here", "Add as stop"]
    page.keyboard.press("Escape")
    assert page.locator(".map-menu").is_hidden()
    _contextmenu(page)
    page.mouse.click(100, 600)  # elsewhere closes it
    assert page.locator(".map-menu").is_hidden()


def test_directions_to_here_fills_the_destination_with_a_pin_and_replans_once(browser):
    page = _page(browser, PLAN)
    page.evaluate("window.sentAll = []")
    at = page.evaluate("(() => { const r = document.querySelector('.map').getBoundingClientRect(); const p = window.view.map.containerPointToLatLng([300 - r.left, 300 - r.top]); return [p.lat, p.lng]; })()")
    _contextmenu(page)
    page.get_by_role("button", name="Directions to here").click()
    assert page.input_value("input[name=destination]") == "Map point" and _pins(page) == ["end"]
    assert page.locator(".map-menu").is_hidden()
    page.wait_for_function("window.sentAll.length === 1")
    page.wait_for_timeout(900)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["destination"] == f"{at[0]:.5f},{at[1]:.5f}"
    _contextmenu(page, 400, 400)
    page.get_by_role("button", name="Directions from here").click()
    assert page.input_value("input[name=origin]") == "Map point" and _pins(page) == ["end", "start"]


def test_add_as_stop_until_two_stops_exist(browser):
    page = _page(browser, PLAN)
    for n in (1, 2):
        _contextmenu(page, 200 + 50 * n, 300)
        page.get_by_role("button", name="Add as stop").click()
        assert page.locator(".stop-row").count() == n
    assert page.locator(".stop-row input[name=stop]").evaluate_all("els => els.map((e) => e.value)") == ["Map point", "Map point"]
    assert len(_pins(page)) == 2
    _contextmenu(page)
    assert _items(page) == ["Directions from here", "Directions to here"]
    page.fill("input[name=destination]", "Blankenese")
    assert len(_sent(page)["via"]) == 2


def test_long_press_on_touch_opens_the_menu_and_a_move_cancels_it(browser):
    page = _page(browser, PLAN)
    fire = lambda kind, x, y: page.evaluate("""([kind, x, y]) => document.querySelector('.map').dispatchEvent(new PointerEvent(kind,
        { bubbles: true, pointerType: 'touch', clientX: x, clientY: y, pointerId: 1 }))""", [kind, x, y])
    fire("pointerdown", 300, 300)
    page.wait_for_timeout(300)
    assert page.locator(".map-menu").is_hidden()  # not yet
    page.wait_for_selector(".map-menu:not([hidden])")
    assert "Directions to here" in _items(page)
    fire("pointerup", 300, 300)
    page.keyboard.press("Escape")
    fire("pointerdown", 300, 300)
    fire("pointermove", 340, 340)
    page.wait_for_timeout(800)
    assert page.locator(".map-menu").is_hidden()
    fire("pointerdown", 300, 300)
    fire("pointerup", 300, 300)  # a short tap
    page.wait_for_timeout(700)
    assert page.locator(".map-menu").is_hidden()


def test_google_context_menu_and_long_press(browser):
    page = _page(browser, PLAN, google=True)
    right = lambda lat, lon: page.evaluate("""(a) => __g.map.h.rightclick({ latLng: { lat: () => a[0], lng: () => a[1] }, domEvent: { clientX: 300, clientY: 300 } })""", [lat, lon])
    page.mouse.click(150, 150)
    assert page.locator(".map-menu").is_hidden()
    right(53.61234567, 9.98765432)
    assert _items(page) == ["Directions from here", "Directions to here", "Add as stop"]
    page.get_by_role("button", name="Directions to here").click()
    assert page.input_value("input[name=destination]") == "Map point" and _sent(page)["destination"] == "53.61235,9.98765"
    assert page.evaluate("__g.markers.filter((m) => m.o.hmPin && m.m).map((m) => m.o.hmPin)") == ["end"]
    page.evaluate("""() => document.querySelector('.map').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch', clientX: 400, clientY: 200, pointerId: 1 }))""")
    page.wait_for_selector(".map-menu:not([hidden])")
    page.get_by_role("button", name="Directions from here").click()
    assert page.input_value("input[name=origin]") == "Map point"
    assert page.evaluate("__g.markers.filter((m) => m.o.hmPin && m.m).map((m) => m.o.hmPin).sort()") == ["end", "start"]


def test_clicking_a_route_still_selects_it(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && ++k === 5)
        l._path.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); }""")
    assert "sel" in page.locator(".opt").nth(1).get_attribute("class")
    g = _page(browser, PLAN, google=True)
    g.evaluate("__g.lines[4].h.click()")
    assert "sel" in g.locator(".opt").nth(1).get_attribute("class")
