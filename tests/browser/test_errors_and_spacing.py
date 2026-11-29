"""Readable errors for rejected calls (HA websocket errors are objects) and the dividers between the form groups (invented data)."""
import os

from test_book import _calls, _panel, _q
from test_gm_style import PLAN, _page, browser  # noqa: F401
from test_routes_ui import _draft, _rows
from test_saved_plans_ui import _open_list, _setup


def _fail(page, svc, value, once=False):
    page.evaluate("([svc, v, once]) => { window.failSvc = svc; window.failWith = v; window.failOnce = once; }", [svc, value, once])


def _discard_current(page):
    _q(page, ".list-head button.discard-plan").click()
    _q(page, ".list-head button.discard-yes").click()


def _shadow_text(page):
    return page.evaluate("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent + document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm').innerText")


def test_a_ws_error_object_shows_its_message_and_discard_works_again(browser):
    page = _panel(browser, plan=dict(PLAN, draft_id="d9"))
    _fail(page, "plan_discard", {"code": "not_found", "message": "Plan not found"}, once=True)
    _discard_current(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent.includes('Plan not found')")
    assert "[object Object]" not in _shadow_text(page)
    assert _q(page, ".list-head button.discard-plan").count() == 1 and _q(page, ".opt").count() >= 1  # the plan stays, the button is back
    _discard_current(page)  # the second attempt goes through
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length === 0")
    assert _calls(page)[-1][2] == {"draft_id": "d9"}


def test_connection_loss_says_home_assistant_is_not_reachable(browser):
    for value in ({"code": 3, "message": "Connection lost"}, 3, {"code": 3}, "connection lost", {"message": "WebSocket closed"}, {"status": 503}):
        page = _panel(browser, plan=dict(PLAN, draft_id="d9"))
        _fail(page, "plan_discard", value)
        _discard_current(page)
        page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent.includes('Home Assistant is not reachable. Try again in a moment.')")
        assert "[object Object]" not in _shadow_text(page) and _q(page, ".list-head button.discard-plan").count() == 1
        page.close()


def test_a_bare_object_or_nothing_never_renders_object_object(browser):
    page = _panel(browser, plan=dict(PLAN, draft_id="d9"))
    _fail(page, "plan_discard", {})
    _discard_current(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent.includes('Something went wrong')")
    assert "[object Object]" not in _shadow_text(page)


def test_a_list_discard_keeps_the_item_and_the_button_after_a_failure(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_draft(4, "A"), _draft(3, "B")])
    _open_list(page); _rows(page)
    _fail(page, "plan_discard", {"code": "unknown_error", "message": "Unknown route"}, once=True)
    _q(page, ".saved-item >> nth=0 >> button.saved-delete").click()
    _q(page, ".saved-item >> nth=0 >> button.saved-delete-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.saved-item .fb-err').textContent === 'Unknown route'")
    assert _q(page, ".saved-item").count() == 2 and _q(page, ".saved-item >> nth=0 >> button.saved-delete").count() == 1
    _q(page, ".saved-item >> nth=0 >> button.saved-delete").click()
    _q(page, ".saved-item >> nth=0 >> button.saved-delete-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 1")


def test_listing_save_and_plan_errors_are_readable_too(browser):
    page = _panel(browser, plan=PLAN)
    _fail(page, "plans_saved", {"code": 3, "message": "Connection lost"})
    _q(page, "details.saved > summary").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent.includes('not reachable')")
    _fail(page, "plan_save", {"code": "not_found", "message": "Unknown option"})
    _q(page, ".opt >> nth=0").click(position={"x": 20, "y": 10})
    _q(page, ".opt >> nth=0 >> button.save-plan").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.textContent.includes('Unknown option')")
    assert "[object Object]" not in _shadow_text(page) and _q(page, ".opt >> nth=0 >> button.save-plan").is_enabled()


def test_the_form_groups_are_separated_by_slim_dividers_with_more_space(browser):
    page = _page(browser, PLAN)
    groups = [".stops-group", ".time-group", ".settings-group"]
    assert page.locator("form.trip > .divider").count() == 2 and page.locator(".list-head").locator("xpath=preceding-sibling::*[1]").get_attribute("class") == "divider"
    tops = [page.locator(g).bounding_box() for g in groups]
    for a, b in zip(tops, tops[1:]):
        assert b["y"] - (a["y"] + a["height"]) >= 40  # clearly apart, with the divider between
    assert "Date and time" not in page.locator("form.trip").inner_text() and page.locator("input[name=when]").get_attribute("aria-label") == "Date and time"
    rows = page.locator(".time-group").evaluate("""g => { const r = (e) => e.getBoundingClientRect(); const when = g.querySelector('input[name=when]'), ret = g.querySelector('.add-return');
      return r(ret).top - r(when).bottom; }""")
    assert rows <= 12  # the return sits right under the time: normal row spacing, no divider
    d = page.locator("form.trip > .divider").first
    box = d.bounding_box()
    assert 100 <= box["width"] or box["width"] > 0
    svg = d.locator("svg").bounding_box()
    assert svg["height"] <= 12 and svg["width"] <= 130 and d.locator("svg circle").count() == 2 and d.locator("svg path").count() == 1
    assert d.evaluate("e => getComputedStyle(e).opacity") == "0.45"
    mobile = _page(browser, PLAN, size="mobile")
    assert mobile.locator("form.trip > .divider svg").first.bounding_box()["width"] <= 100
    gap = mobile.locator(".time-group").bounding_box()["y"] - (mobile.locator(".stops-group").bounding_box()["y"] + mobile.locator(".stops-group").bounding_box()["height"])
    assert 30 <= gap <= 60  # compact on a narrow screen


def test_screenshot_form_with_dividers(browser):
    page = _page(browser, PLAN, dark=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); hm.style.setProperty('--divider-color', 'rgba(255,255,255,.3)'); }""")
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_dividers.png")
