"""Party avatars and the modes box list (invented names; the image route is a stub)."""
import os

from test_book import _panel, _q
from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401

MEMBERS = [{"name": "Ada", "kind": "adult", "icon": "adult-tall"}, {"name": "Ben", "kind": "adult", "icon": "adult-small"},
           {"name": "Cleo", "kind": "booster", "icon": "child"}, {"name": "Dov", "kind": "seat", "icon": "toddler"}]


def test_each_member_gets_the_figure_of_the_icon_field_on_one_baseline(browser):
    page = _panel(browser, plan=PLAN, members=MEMBERS)
    assert _q(page, ".member svg.figure").evaluate_all("els => els.map((e) => e.dataset.figure)") == ["adult-tall", "adult-small", "child", "toddler"]
    boxes = _q(page, ".member svg.figure").evaluate_all("""els => els.map((e) => { const b = e.getBBox(); return [b.y, b.y + b.height, b.height]; })""")
    assert len({round(b[1], 1) for b in boxes}) == 1 and round(boxes[0][1]) == 39  # one common baseline
    heights = [b[2] / boxes[0][2] for b in boxes]
    for got, want in zip(heights, (1.0, 0.88, 0.62, 0.45)):
        assert abs(got - want) < 0.06, (got, want)
    sizes = _q(page, ".member svg.figure").evaluate_all("els => els.map((e) => e.getBoundingClientRect().height)")
    assert all(abs(h - 40) < 1 for h in sizes)  # drawn at 40 px, not smaller
    assert _q(page, ".member svg.figure >> nth=0 >> path[fill-opacity]").count() == 1  # the face tone
    markup = _q(page, ".member svg.figure").evaluate_all("els => els.map((e) => e.innerHTML)")
    assert len(set(markup)) == 4  # distinct at button size


def test_a_missing_or_unknown_icon_falls_back_to_the_kind(browser):
    page = _panel(browser, plan=PLAN, members=[{"name": "Ada", "kind": "adult"}, {"name": "Dov", "kind": "seat", "icon": "bogus"}])
    assert _q(page, ".member svg.figure").evaluate_all("els => els.map((e) => e.dataset.figure)") == ["adult-tall", "toddler"]


def test_selected_members_have_an_accent_ring_and_the_others_are_dimmed(browser):
    page = _panel(browser, plan=PLAN, members=MEMBERS)
    on, off = _q(page, ".member.on"), _q(page, ".member:not(.on)")
    assert on.count() == 1 and off.count() == 3
    colour = lambda loc: loc.evaluate("(e) => getComputedStyle(e).color")
    assert off.first.evaluate("(e) => getComputedStyle(e).opacity") == "1" and colour(off.first) != colour(on)  # dimmed by colour, not opacity
    assert on.evaluate("(e) => getComputedStyle(e).boxShadow") != "none" and off.first.evaluate("(e) => getComputedStyle(e).boxShadow") == "none"


def _submit(page):
    page.evaluate("window.sent = null")
    page.fill("input[name=destination]", "Ziel")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def _mode(page, mode):
    page.click(f".mode-box[data-mode={mode}]")


def test_modes_are_a_row_of_boxes_all_on_and_toggling_sends_the_exclude_list(browser):
    page = _page(browser, PLAN)
    assert page.locator(".mode-box").evaluate_all("els => els.map((e) => e.dataset.mode)") == ["bike", "cargo_bike", "stadtrad", "rapid", "bus", "train", "ferry", "car_share"]
    assert page.locator(".mode-box.on").count() == 8 and page.locator(".mode-box svg").count() == 8
    assert page.locator(".mode-box[data-mode=cargo_bike] svg path").count() >= 3
    assert "exclude" not in _submit(page)  # nothing switched off: omitted
    _mode(page, "bus"); _mode(page, "stadtrad")
    assert page.locator(".mode-box.on").count() == 6
    assert _submit(page)["exclude"] == ["stadtrad", "bus"]
    _mode(page, "cargo_bike")  # independent of the own bike
    assert _submit(page)["exclude"] == ["cargo_bike", "stadtrad", "bus"] and page.locator(".mode-box[data-mode=bike]").get_attribute("aria-pressed") == "true"
    _mode(page, "cargo_bike")
    _mode(page, "bus")
    assert _submit(page)["exclude"] == ["stadtrad"]


def test_the_last_active_box_cannot_be_switched_off(browser):
    page = _page(browser, PLAN)
    for m in ("bike", "cargo_bike", "stadtrad", "rapid", "bus", "train", "ferry"):
        _mode(page, m)
    assert page.locator(".mode-box.on").count() == 1
    _mode(page, "car_share")
    assert page.locator(".mode-box.on").count() == 1 and page.locator(".mode-box.on").get_attribute("data-mode") == "car_share"
    assert len(_submit(page)["exclude"]) == 7


def test_the_state_is_remembered_and_a_toggle_replans_once(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { const m = {}; Object.defineProperty(window, "localStorage", { configurable: true,
      value: { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; } } }); }""")
    page.fill("input[name=destination]", "Blankenese"); page.keyboard.press("Tab")
    page.wait_for_function("(window.sentAll || []).length >= 1")
    page.wait_for_timeout(300)
    page.evaluate("window.sentAll = []")
    _mode(page, "ferry")
    page.wait_for_timeout(300)
    assert page.evaluate("window.sentAll.length") == 0  # debouncing
    page.wait_for_function("window.sentAll.length === 1")
    page.wait_for_timeout(900)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["exclude"] == ["ferry"]
    page.evaluate("""() => { const host = document.createElement('div'); host.id = 'second'; document.body.append(host);
      HmMap.mount(host, window.L, { planTrip: async () => ({}) }); }""")
    assert page.locator("#second .mode-box.on").count() == 7 and page.locator("#second .mode-box[data-mode=ferry]").get_attribute("aria-pressed") == "false"


def test_screenshot_party_and_modes(browser):
    page = _panel(browser, plan=PLAN, members=MEMBERS)
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--primary-background-color', '#111'); }""")
    _q(page, ".mode-box[data-mode=ferry]").click()
    _q(page, ".mode-box[data-mode=bus]").click()
    _q(page, ".member >> nth=1").click()
    if os.environ.get("HM_SHOT_DIR"):
        _q(page, ".party").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_party_modes.png")
        _q(page, "form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_party_modes_form.png")


def _names(page):
    return page.eval_on_selector_all(".member.on", "els => els.map((e) => e.textContent.trim())")


def test_family_button_selects_everyone_and_a_second_tap_returns_to_the_user(browser):
    page = _page(browser, PLAN, data=dict(DATA, party_members=MEMBERS), user="Ben Example")
    assert page.locator(".party .members > *").first.get_attribute("class").startswith("family")  # at the start of the row
    assert page.locator("button.family").inner_text().strip() == "Family" and page.locator("button.family svg").count() == 1
    assert _names(page) == ["Ben"] and page.locator("button.family.on").count() == 0
    page.fill("input[name=destination]", "Blankenese"); page.keyboard.press("Tab")
    page.wait_for_function("(window.sentAll || []).length >= 1")
    page.wait_for_timeout(300)
    page.evaluate("window.sentAll = []")
    page.click("button.family")
    assert _names(page) == ["Ada", "Ben", "Cleo", "Dov"] and page.locator("button.family.on").count() == 1
    page.wait_for_function("window.sentAll.length === 1")
    page.wait_for_timeout(900)
    assert page.evaluate("window.sentAll.length") == 1 and page.evaluate("window.sentAll[0].party") == ["Ada", "Ben", "Cleo", "Dov"]
    page.click("button.family")  # active: back to the signed-in user
    assert _names(page) == ["Ben"] and page.locator("button.family.on").count() == 0
    page.wait_for_function("window.sentAll.length === 2")
    page.wait_for_timeout(900)
    assert page.evaluate("window.sentAll.length") == 2 and page.evaluate("window.sentAll[1].party") == ["Ben"]


def test_family_is_active_when_everyone_is_selected_by_hand(browser):
    page = _page(browser, PLAN, data=dict(DATA, party_members=MEMBERS), user="Ada X")
    for n in (1, 2, 3):
        assert page.locator("button.family.on").count() == 0
        page.locator(".member").nth(n).click()
    assert page.locator("button.family.on").count() == 1 and page.locator("button.family").get_attribute("aria-pressed") == "true"
    page.locator(".member").nth(3).click()
    assert page.locator("button.family.on").count() == 0


def test_modes_have_a_label_and_wrap_into_two_rows_without_breaking_a_label(browser):
    page = _page(browser, PLAN, size="mobile", data=dict(DATA, party_members=MEMBERS), user="Ada X")  # 400 px wide; the form is folded away once a plan shows
    page.evaluate("document.querySelector('details.trip').open = true")
    assert page.locator(".modes > div").first.inner_text() == "Modes"
    assert page.locator(".party > div").first.evaluate("(e) => getComputedStyle(e).fontSize + getComputedStyle(e).opacity") == \
        page.locator(".modes > div").first.evaluate("(e) => getComputedStyle(e).fontSize + getComputedStyle(e).opacity")  # same style as "Travel party"
    boxes = page.locator(".mode-box").evaluate_all("els => els.map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })")
    assert len(boxes) == 8 and len({round(b[1]) for b in boxes}) == 2  # exactly two rows
    assert len({round(b[2]) for b in boxes}) == 1 and len({round(b[3]) for b in boxes}) == 1  # one size
    assert sorted({round(b[1]) for b in boxes}) and [round(b[1]) for b in boxes[:4]] == [round(boxes[0][1])] * 4
    lines = page.locator(".mode-box .nm").evaluate_all("els => els.map((e) => [e.getBoundingClientRect().height, parseFloat(getComputedStyle(e).lineHeight)])")
    assert all(h <= lh + 1 for h, lh in lines), lines  # every label is a single line
    assert page.locator(".mode-box .nm").evaluate_all("els => els.every((e) => e.scrollWidth <= e.clientWidth + 1)")
    gaps = {round(boxes[i + 1][0] - boxes[i][0] - boxes[i][2]) for i in range(3)}
    assert gaps == {6}


def test_screenshot_modes_dark_mobile_and_desktop(browser):
    for size in ("mobile", "desktop"):
        page = _page(browser, PLAN, size=size, dark=True, data=dict(DATA, party_members=MEMBERS), user="Ada X")
        page.evaluate("document.querySelector('details.trip').open = true")
        page.evaluate("""() => { const hm = document.querySelector('.hm');
          hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
          hm.style.setProperty('--primary-background-color', '#111'); }""")
        page.click(".mode-box[data-mode=ferry]")
        if os.environ.get("HM_SHOT_DIR"):
            page.locator("form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_modes_{size}.png")
