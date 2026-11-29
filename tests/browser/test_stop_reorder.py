"""Reordering the rows of the route block (From, stops, To): drag handle (pointer events), Alt+Up/Down. Invented places."""
import os

from test_gm_style import PLAN, _page, browser  # noqa: F401
from test_map_menu import _contextmenu, _pins


def _setup(browser, stops=2, **kw):
    page = _page(browser, PLAN, **kw)
    for _ in range(stops):
        page.click("button.add-stop")
    names = ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"] if stops == 2 else ["Ada Start", "Ben Stop", "Dov Ziel"]
    for sel, text in zip(["input[name=origin]", *[f".stop-row >> nth={i} >> input[name=stop]" for i in range(stops)], "input[name=destination]"], names):
        page.fill(sel, text)
        page.press(sel, "Tab")  # commit
    page.wait_for_timeout(900)  # the auto re-plan of the setup settles
    page.evaluate("window.sentAll = []; window.sent = null")
    return page


def _order(page):
    return page.evaluate("""() => ['origin', 'stop', 'stop', 'destination'].length && [...document.querySelectorAll('.rcol input[type=text]')].map((e) => e.value)""")


def _handles(page):
    return page.locator(".rcol .drag-handle")


def _centre(loc):
    b = loc.bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def _drag(page, src, target_y, steps=8):
    x, y = _centre(_handles(page).nth(src))
    page.mouse.move(x, y); page.mouse.down()
    page.mouse.move(x, (y + target_y) / 2, steps=steps); page.mouse.move(x, target_y, steps=steps)
    return x


def _calls(page):
    page.wait_for_timeout(1000)  # past the re-plan debounce
    return page.evaluate("window.sentAll")


def test_stops_have_no_stay_input_and_no_stay_is_sent(browser):
    page = _setup(browser)
    assert page.locator(".stop-row input[type=number], .stop-row input.stay").count() == 0 and "Stay" not in page.locator(".stop-row").first.inner_text()
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")
    sent = page.evaluate("window.sent")
    assert sent["via"] == ["Ben Stop", "Cleo Stop"] and "stay_min" not in sent


def test_old_saved_stay_values_are_ignored(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { const m = { 'hamburg_mobility.trip_form': JSON.stringify({ fields: { destination: { t: 'Dov Ziel', v: null }, stops: [{ t: 'Ben Stop', v: null, stay: 45 }] } }) };
      Object.defineProperty(window, 'localStorage', { configurable: true, value: { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; } } });
      const host = document.createElement('div'); host.id = 'second'; document.body.append(host);
      HmMap.mount(host, window.L, { planTrip: async (d) => { window.second = d; return {}; } }); }""")
    assert page.locator("#second .stop-row input[name=stop]").input_value() == "Ben Stop" and page.locator("#second input.stay").count() == 0
    page.locator("#second button[type=submit]").click(); page.wait_for_function("window.second")
    assert "stay_min" not in page.evaluate("window.second")


def test_handles_show_only_with_a_stop_on_every_row_and_the_rail_follows_position(browser):
    page = _page(browser, PLAN)
    assert _handles(page).count() == 2 and not _handles(page).first.is_visible()
    page.click("button.add-stop")
    assert _handles(page).count() == 3 and all(_handles(page).nth(i).is_visible() for i in range(3))
    assert _handles(page).first.get_attribute("aria-label") and _handles(page).first.evaluate("e => e.tabIndex") >= 0
    assert page.locator(".rcol .rail-start, .rcol .rail-stop").count() == 2 and page.locator(".rcol .rail-end").count() == 1
    x = _handles(page).first.bounding_box()["x"]; r = page.locator(".rcol .rail-cell").first.bounding_box()["x"]
    assert x < r  # the handle sits left of the rail
    page.click(".stop-row .stop-remove")
    assert not _handles(page).first.is_visible()


def test_dragging_the_last_stop_above_the_first_row_makes_it_the_start(browser):
    page = _setup(browser)
    top = page.locator("input[name=origin]").bounding_box()
    _drag(page, 2, top["y"] + 2)
    assert page.locator(".drag-ph").count() == 1 and page.locator(".rcol .dragging").count() == 1  # placeholder gap while dragging
    page.mouse.up()
    assert page.locator(".drag-ph").count() == 0 and page.locator(".rcol .dragging").count() == 0
    assert _order(page) == ["Cleo Stop", "Ada Start", "Ben Stop", "Dov Ziel"]
    calls = _calls(page)
    assert len(calls) == 1  # one drop, one plan
    assert calls[0]["origin"] == "Cleo Stop" and calls[0]["via"] == ["Ada Start", "Ben Stop"] and calls[0]["destination"] == "Dov Ziel"
    assert page.locator(".rcol .rail-end").count() == 1  # the markers follow the position, the pin stays last


def test_dragging_the_destination_above_a_stop_swaps_them(browser):
    page = _setup(browser)
    stop2 = page.locator(".stop-row >> nth=1 >> input[name=stop]").bounding_box()
    _drag(page, 3, stop2["y"] + 2)
    page.mouse.up()
    assert _order(page) == ["Ada Start", "Ben Stop", "Dov Ziel", "Cleo Stop"]
    calls = _calls(page)
    assert len(calls) == 1 and calls[0]["origin"] == "Ada Start" and calls[0]["via"] == ["Ben Stop", "Dov Ziel"] and calls[0]["destination"] == "Cleo Stop"


def test_a_drop_in_place_changes_nothing_and_escape_cancels(browser):
    page = _setup(browser)
    _drag(page, 1, page.locator("input[name=origin]").bounding_box()["y"] - 5)
    page.keyboard.press("Escape")
    page.mouse.up()
    assert _order(page) == ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"] and page.locator(".drag-ph").count() == 0
    assert page.locator(".rcol .dragging, .rcol .shifting").count() == 0 and page.evaluate("document.querySelector('.rcol').innerHTML.includes('translateY')") is False
    x, y = _centre(_handles(page).nth(1))
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y + 3, steps=3); page.mouse.up()
    assert _order(page) == ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"] and _calls(page) == []


def test_alt_down_and_alt_up_move_a_row_and_keep_focus_on_it(browser):
    page = _setup(browser)
    _handles(page).nth(0).focus()
    page.keyboard.press("Alt+ArrowDown")
    assert _order(page) == ["Ben Stop", "Ada Start", "Cleo Stop", "Dov Ziel"]
    assert page.evaluate("document.activeElement === document.querySelectorAll('.rcol .drag-handle')[1]")
    page.keyboard.press("Alt+ArrowDown")
    assert _order(page) == ["Ben Stop", "Cleo Stop", "Ada Start", "Dov Ziel"]
    page.keyboard.press("Alt+ArrowUp")
    assert _order(page) == ["Ben Stop", "Ada Start", "Cleo Stop", "Dov Ziel"]
    page.keyboard.press("Alt+ArrowUp"); page.keyboard.press("Alt+ArrowUp")  # the top row cannot go further
    assert _order(page) == ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"]
    page.keyboard.press("ArrowDown")  # without Alt nothing moves
    assert _order(page) == ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"]
    calls = _calls(page)
    assert len(calls) == 1  # the keyboard moves were debounced into one plan
    assert calls[0]["origin"] == "Ada Start"


def test_touch_drag_with_pointer_events_works(browser):
    page = _setup(browser)
    top = page.locator("input[name=origin]").bounding_box()["y"]
    x, y = _centre(_handles(page).nth(1))
    page.evaluate("""([x, y, ty]) => { const hd = document.querySelectorAll('.rcol .drag-handle')[1];
      const ev = (type, yy, tgt) => tgt.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, pointerId: 7, pointerType: 'touch', isPrimary: true, button: 0, clientX: x, clientY: yy }));
      ev('pointerdown', y, hd); ev('pointermove', (y + ty) / 2, document); ev('pointermove', ty, document); ev('pointerup', ty, document); }""", [x, y, top + 2])
    assert _order(page) == ["Ben Stop", "Ada Start", "Cleo Stop", "Dov Ziel"]
    calls = _calls(page)
    assert len(calls) == 1 and calls[0]["origin"] == "Ben Stop" and calls[0]["via"] == ["Ada Start", "Cleo Stop"]


def test_the_map_pins_follow_their_rows(browser):
    page = _page(browser, PLAN)
    page.click("button.add-stop")
    page.fill("input[name=destination]", "Dov Ziel")
    _contextmenu(page, 300, 300)
    page.get_by_role("button", name="Directions from here").click()
    assert page.input_value("input[name=origin]") == "Map point" and _pins(page) == ["start"]
    page.focus(".rcol .drag-handle >> nth=0")
    page.keyboard.press("Alt+ArrowDown")
    assert page.input_value(".stop-row input[name=stop]") == "Map point" and page.input_value("input[name=origin]") == ""
    assert _pins(page) == ["via1"]  # the pin of the first stop, not the start
    page.keyboard.press("Alt+ArrowDown")
    assert page.input_value("input[name=destination]") == "Map point" and _pins(page) == ["end"]


def test_screenshot_mid_drag_dark(browser):
    page = _setup(browser, dark=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); hm.style.setProperty('--divider-color', 'rgba(255,255,255,.3)'); }""")
    _drag(page, 2, page.locator("input[name=origin]").bounding_box()["y"] + 22)
    if os.environ.get("HM_SHOT_DIR"):
        page.locator(".trip").first.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_drag.png")
    page.mouse.up()


def _mobile_two_stops(browser, dark=False):
    page = _page(browser, PLAN, size="mobile", dark=dark)
    page.evaluate("document.querySelector('details.trip').open = true")
    page.click("button.add-stop"); page.click("button.add-stop")
    for sel, text in zip(["input[name=origin]", ".stop-row >> nth=0 >> input[name=stop]", ".stop-row >> nth=1 >> input[name=stop]", "input[name=destination]"],
                         ["Ada Start", "Ben Stop", "Cleo Stop", "Dov Ziel"]):
        page.fill(sel, text)
    return page


def test_remove_buttons_sit_inline_at_the_right_so_all_rows_are_equal_at_400px(browser):
    page = _mobile_two_stops(browser)
    rows = page.locator(".rcol .rrow")
    assert rows.count() == 4
    boxes = [rows.nth(i).bounding_box() for i in range(4)]
    inputs = [rows.nth(i).locator("input[type=text]").bounding_box() for i in range(4)]
    assert len({round(b["height"]) for b in boxes}) == 1  # equal row heights
    assert len({round(b["width"]) for b in inputs}) == 1 and len({round(b["x"]) for b in inputs}) == 1  # equal input width
    xs = page.locator(".rcol .stop-remove")
    assert xs.count() == 2 and rows.nth(0).locator(".stop-remove").count() == 0 and rows.nth(3).locator(".stop-remove").count() == 0
    for i in (1, 2):
        b, inp = xs.nth(i - 1).bounding_box(), inputs[i]
        assert abs((b["y"] + b["height"] / 2) - (inp["y"] + inp["height"] / 2)) < 2  # same line as its input
        assert b["x"] >= inp["x"] + inp["width"] - 1 and b["width"] <= 34  # right of the input, in the reserved column
    route = page.locator(".route").bounding_box()
    sw = page.locator("button.swap").bounding_box()
    assert sw["x"] >= max(b["x"] + b["width"] for b in (xs.nth(0).bounding_box(), xs.nth(1).bounding_box())) - 1  # own column to the right
    assert abs((sw["y"] + sw["height"] / 2) - (route["y"] + sum(b["height"] for b in boxes) / 2)) < 12  # centred over the rows
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_screenshot_two_stops_400px_dark(browser):
    page = _mobile_two_stops(browser, dark=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); hm.style.setProperty('--divider-color', 'rgba(255,255,255,.3)'); }""")
    if os.environ.get("HM_SHOT_DIR"):
        page.locator("form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_stops400.png")


def test_arrive_by_reads_arrive_at_1st_stop_by_with_stops_and_sends_both(browser):
    page = _page(browser, PLAN)
    arrive = page.locator(".seg button", has_text="Arrive")
    assert arrive.first.inner_text() == "Arrive by"
    page.click("button.add-stop")
    assert arrive.first.inner_text() == "Arrive at 1st stop by"
    page.click("button.add-stop")
    assert arrive.first.inner_text() == "Arrive at 1st stop by"
    arrive.first.click()
    page.fill("input[name=destination]", "Dov Ziel"); page.fill(".stop-row >> nth=0 >> input[name=stop]", "Ben Stop")
    page.evaluate("window.sent = null"); page.click("button[type=submit]"); page.wait_for_function("window.sent")
    sent = page.evaluate("window.sent")
    assert sent["arrive_by"] is True and sent["via"] == ["Ben Stop"]
    page.click(".stop-row >> nth=1 >> button.stop-remove"); page.click(".stop-row >> nth=0 >> button.stop-remove")
    assert arrive.first.inner_text() == "Arrive by" and page.locator(".seg button.on", has_text="Arrive").count() == 1
