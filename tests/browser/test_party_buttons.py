"""Travel party: one toggle button per household member (invented names), select as fallback."""
import json
import os

from test_gm_style import DATA, PLAN, _page, _texts, browser  # noqa: F401  (browser is the shared fixture)

MEMBERS = [{"name": "Ada", "kind": "adult"}, {"name": "Ben", "kind": "adult"},
           {"name": "Cleo", "kind": "booster"}, {"name": "Dov", "kind": "seat"}]
WITH = dict(DATA, party_members=MEMBERS)


def _submit(page):
    page.evaluate("window.sent = null")
    page.fill("input[name=destination]", "Ziel")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    return page.evaluate("window.sent")


def _on(page):
    return page.eval_on_selector_all(".member.on", "els => els.map(e => e.textContent.trim())")


def test_buttons_render_from_map_data_with_icons(browser):
    page = _page(browser, PLAN, data=WITH, user="Ben Example")
    assert _texts(page, "form.trip .member") == ["Ada", "Ben", "Cleo", "Dov"]
    assert page.locator(".member svg").count() == 4
    assert page.locator("select[name=profile]").count() == 0
    # without an icon in the data the figure follows the kind
    assert page.eval_on_selector_all(".member svg", "els => els.map(e => e.dataset.figure)") == ["adult-tall", "adult-tall", "child", "toddler"]
    assert all(h >= 44 for h in page.eval_on_selector_all(".member", "els => els.map(e => e.getBoundingClientRect().height)"))


def test_active_user_is_preselected_by_first_name_else_first_adult(browser):
    assert _on(_page(browser, PLAN, data=WITH, user="ben EXAMPLE")) == ["Ben"]
    assert _on(_page(browser, PLAN, data=WITH, user="Somebody Else")) == ["Ada"]
    assert _on(_page(browser, PLAN, data=WITH, user=None)) == ["Ada"]
    assert _on(_page(browser, PLAN, data=dict(DATA, party_members=MEMBERS[2:] + MEMBERS[:1]), user="Cleo X")) == ["Cleo"]


def test_toggling_changes_the_sent_party_and_profile_is_not_sent(browser):
    page = _page(browser, PLAN, data=WITH, user="Ada")
    sent = _submit(page)
    assert sent["party"] == ["Ada"] and "profile" not in sent
    page.click(".member >> text=Cleo")
    page.click(".member >> text=Dov")
    assert _submit(page)["party"] == ["Ada", "Cleo", "Dov"]
    page.click(".member >> text=Ada")
    assert _on(page) == ["Cleo", "Dov"]


def test_plan_is_disabled_without_an_adult_and_says_why(browser):
    page = _page(browser, PLAN, data=WITH, user="Ada")
    page.click(".member >> text=Cleo")
    page.click(".member >> text=Ada")
    assert page.locator("button[type=submit]").is_disabled()
    assert "adult" in page.locator(".party-hint").inner_text().lower() and page.locator(".party-hint").is_visible()
    page.click(".member >> text=Ben")
    assert page.locator("button[type=submit]").is_enabled() and page.locator(".party-hint").is_hidden()


def test_select_is_the_fallback_without_members(browser):
    page = _page(browser, PLAN, data=DATA)
    assert page.locator(".member").count() == 0
    assert page.locator("select[name=profile]").count() == 1
    page.fill("input[name=destination]", "Ziel")
    page.select_option("select[name=profile]", "family")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    sent = page.evaluate("window.sent")
    assert sent["profile"] == "family" and "party" not in sent


def test_screenshot_party_form(browser):
    page = _page(browser, PLAN, data=WITH, dark=True, user="Ben Example")
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    page.click(".member >> text=Cleo")
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_party.png")
