"""The return trip is optional: Add return, a depart/arrive toggle, a time, and a remove button."""
import os

from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401


def _sent(page):
    page.evaluate("window.sent = null")
    page.fill("input[name=destination]", "Ziel")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def test_no_return_field_until_add_return(browser):
    page = _page(browser, PLAN)
    assert page.locator("input[name=return_time]").is_hidden() and page.locator(".return-box").is_hidden()
    assert page.locator("button.add-return").inner_text().strip() == "Add return" and page.locator("button.add-return svg").count() == 1
    assert "Return trip" not in page.locator("form.trip").inner_text()
    assert "return_leave_at" not in _sent(page) and "return_at" not in page.evaluate("window.sent")
    page.click("button.add-return")
    assert page.locator(".return-box").is_visible() and page.locator("button.add-return").is_hidden()
    assert page.locator(".return-box .return-head").inner_text().strip() == "Return"
    d, r = page.locator("input[name=when]").bounding_box(), page.locator(".return-box").bounding_box()
    assert r["y"] > d["y"]  # under the date and time


def test_depart_sends_return_leave_at_only_and_arrive_sends_return_at_only(browser):
    page = _page(browser, PLAN)
    page.click("button.add-return")
    page.fill("input[name=return_time]", "2031-03-05T18:00")
    assert page.locator("button.ret-depart.on").count() == 1
    sent = _sent(page)
    assert sent["return_leave_at"] == "2031-03-05 18:00:00" and "return_at" not in sent
    page.click("button.ret-arrive")
    assert page.locator("button.ret-arrive.on").count() == 1 and page.locator("button.ret-depart.on").count() == 0
    sent = _sent(page)
    assert sent["return_at"] == "2031-03-05 18:00:00" and "return_leave_at" not in sent
    page.fill("input[name=return_time]", "")
    sent = _sent(page)
    assert "return_at" not in sent and "return_leave_at" not in sent  # an empty return sends nothing


def test_the_cross_removes_the_return_and_replans_once(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=destination]", "Blankenese"); page.keyboard.press("Tab")
    page.wait_for_function("(window.sentAll || []).length >= 1")
    page.wait_for_timeout(300)
    page.click("button.add-return")
    page.fill("input[name=return_time]", "2031-03-05T20:00")
    page.wait_for_timeout(1000)
    page.evaluate("window.sentAll = []")
    page.click("button.return-remove")
    assert page.locator(".return-box").is_hidden() and page.locator("button.add-return").is_visible() and page.input_value("input[name=return_time]") == ""
    page.wait_for_function("window.sentAll.length >= 1")
    page.wait_for_timeout(1000)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and "return_at" not in sent[0] and "return_leave_at" not in sent[0]


def test_the_auto_adjust_applies_to_an_arrive_return_too(browser):
    page = _page(browser, PLAN)
    page.click("button.add-return"); page.click("button.ret-arrive")
    page.fill("input[name=when]", "2031-03-05T08:00")
    page.fill("input[name=return_time]", "2031-03-05T20:00")
    page.fill("input[name=when]", "2031-03-05T09:00")
    assert page.input_value("input[name=return_time]") == "2031-03-05T21:00"
    page.fill("input[name=return_time]", "2031-03-05T08:00")
    assert page.input_value("input[name=return_time]") == "2031-03-05T11:00"


def test_the_return_state_is_restored_after_a_reload(browser):
    page = _page(browser, PLAN)
    page.evaluate("""() => { const m = {}; Object.defineProperty(window, "localStorage", { configurable: true,
      value: { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; } } }); }""")
    page.click("button.add-return"); page.click("button.ret-arrive")
    page.fill("input[name=return_time]", "2031-03-05T22:00")
    page.evaluate("""() => { const host = document.createElement('div'); host.id = 'second'; document.body.append(host);
      HmMap.mount(host, window.L, { planTrip: async () => ({}) }); }""")
    assert page.locator("#second .return-box").is_visible() and page.locator("#second button.add-return").is_hidden()
    assert page.locator("#second input[name=return_time]").input_value() == "2031-03-05T22:00" and page.locator("#second button.ret-arrive.on").count() == 1


def test_screenshot_return_open(browser):
    page = _page(browser, PLAN, size="mobile", dark=True)
    page.evaluate("document.querySelector('details.trip').open = true")
    page.evaluate("""() => { const hm = document.querySelector('.hm');
      hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1'); }""")
    page.click("button.add-return"); page.click("button.ret-arrive")
    page.fill("input[name=return_time]", "2031-03-05T18:00")
    if os.environ.get("HM_SHOT_DIR"):
        page.locator("form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_return.png")
