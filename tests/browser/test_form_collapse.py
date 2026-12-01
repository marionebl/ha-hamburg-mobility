"""The trip form collapses to one summary line; toggling changes nothing and plans nothing."""
import os

from test_book import _calls, _panel, _q
from test_gm_style import PLAN, browser  # noqa: F401

MEMBERS = [{"name": "Ada", "kind": "adult", "icon": "adult-tall"}, {"name": "Ben", "kind": "adult", "icon": "adult-tall"},
           {"name": "Cleo", "kind": "booster", "icon": "child"}]


def _filled(browser, size=(1280, 900)):
    page = _panel(browser, plan=PLAN, members=MEMBERS, fresh=True)
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.click(".pm-sum")
    page.click(".member >> text=Ben")
    page.click(".member >> text=Cleo")  # everyone travels
    page.fill("input[name=destination]", "Beispielhof")
    page.fill("input[name=when]", "2026-12-07T07:50")
    return page


def test_toggle_collapses_and_expands_without_planning(browser):
    page = _filled(browser)
    assert _q(page, "details.trip").evaluate("(e) => e.open") and _q(page, "form.trip").is_visible()  # expanded on a fresh start
    _q(page, "details.trip > summary").click()
    assert not _q(page, "details.trip").evaluate("(e) => e.open") and not _q(page, "form.trip").is_visible()
    assert _q(page, ".tsum-line").inner_text() == "Home → Beispielhof · Mo., 07.12. 07:50 · Family"
    _q(page, "details.trip > summary").click()
    assert _q(page, "form.trip").is_visible() and _q(page, "input[name=destination]").input_value() == "Beispielhof"
    assert page.evaluate("window.wsCalls || []") == [] and _calls(page) == []  # no re-plan, no service call


def test_options_stay_usable_while_the_form_is_collapsed_and_the_choice_is_kept(browser):
    page = _filled(browser)
    page.click("button[type=submit]")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length >= 1")
    n = len(page.evaluate("window.wsCalls"))
    _q(page, "details.trip > summary").click()
    _q(page, ".opt >> nth=1").click(position={"x": 20, "y": 10})
    assert _q(page, ".opt >> nth=1").evaluate("(e) => e.classList.contains('open') && e.classList.contains('sel')")
    page.evaluate("async () => { await document.querySelector('hamburg-mobility-panel')._reload(); }")  # a redraw with a route open
    assert not _q(page, "details.trip").evaluate("(e) => e.open")  # the user's choice stays
    assert len(page.evaluate("window.wsCalls")) == n


def test_screenshots_collapsed_form(browser):
    for name, size in (("desktop", (1280, 700)), ("mobile", (390, 800))):
        page = _filled(browser, size)
        _q(page, "details.trip > summary").click()
        page.wait_for_timeout(300)  # the chevron turns
        assert _q(page, ".tsum-line").bounding_box()["width"] > 100
        if os.environ.get("HM_SHOT_DIR"):
            page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/form_collapsed_{name}.png")


def test_summary_row_is_the_same_expanded_and_collapsed(browser):
    page = _filled(browser)
    row = lambda: _q(page, "details.trip > summary").evaluate(
        "(s) => ({text: s.innerText, h: s.getBoundingClientRect().height, line: getComputedStyle(s.querySelector('.tsum-line')).display,"
        " fs: getComputedStyle(s.querySelector('.tsum-line')).fontSize, fw: getComputedStyle(s.querySelector('.tsum-line')).fontWeight})")
    expanded = row()
    _q(page, "details.trip > summary").click()
    collapsed = row()
    assert expanded == collapsed and collapsed["line"] != "none"
    assert "New trip" not in expanded["text"] and _q(page, ".tsum-label").count() == 0
