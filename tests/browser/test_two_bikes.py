"""Family trips with two bikes: both icons side by side, and the second adult's StadtRAD ride as one bullet (invented stations)."""
import os

from test_gm_style import P, PLAN, _leg, _option, _page, browser  # noqa: F401


def _plan(bikes, stadtrad=None):
    opt = _option(0, "bike_transit", [
        _leg("bike", 24, P[0], P[4], "Start", "Ziel", 600, distance_m=4500, bike_kind="cargo_bike")], "Cargo bike")
    if bikes:
        opt["bikes"] = bikes
    if stadtrad:
        opt["stadtrad_for_second_adult"] = stadtrad
    return dict(PLAN, options=[opt, PLAN["options"][0]])


def _icons(page, sel):
    return page.eval_on_selector_all(sel, "els => els.map((e) => e.dataset.icon)")


def test_cargo_bike_plus_bike_shows_both_icons_in_chip_and_leg_row(browser):
    page = _page(browser, _plan(["cargo_bike", "bike"]))
    assert _icons(page, ".opt >> nth=0 >> .chips .chip.bike svg") == ["cargo-bike", "bike"]
    assert _icons(page, ".opt >> nth=0 >> .legs li .licon.bike svg") == ["cargo-bike", "bike"]
    a, b = (page.locator(".opt >> nth=0 >> .chips .chip.bike svg").nth(i).bounding_box() for i in (0, 1))
    assert b["x"] >= a["x"] + a["width"] - 1 and abs(a["y"] - b["y"]) < 2  # side by side
    assert page.locator(".legs li.second-adult").count() == 0  # no StadtRAD line without the second adult's ride


def test_cargo_bike_plus_stadtrad_adds_one_bullet_with_the_stations(browser):
    page = _page(browser, _plan(["cargo_bike", "stadtrad"], {"from": "Dock Nord", "to": "Dock Sued"}))
    assert _icons(page, ".opt >> nth=0 >> .chips .chip.bike svg") == ["cargo-bike", "stadtrad"]
    assert page.locator(".opt >> nth=0 >> .legs li.second-adult").count() == 1
    row = page.locator(".opt >> nth=0 >> .legs li.second-adult")
    assert row.locator(".ltext").inner_text().strip() == "StadtRAD Dock Nord → Dock Sued" and _icons(page, ".opt >> nth=0 >> .legs li.second-adult svg") == ["stadtrad"]
    assert page.locator(".opt >> nth=0 >> .legs li.lleg").count() == 2  # cargo ride, StadtRAD bullet


def test_a_single_bike_option_is_unchanged(browser):
    page = _page(browser, _plan(None))
    assert _icons(page, ".opt >> nth=0 >> .chips .chip.bike svg") == ["cargo-bike"] and page.locator(".second-adult").count() == 0
    page = _page(browser, _plan(["cargo_bike"]))
    assert _icons(page, ".opt >> nth=0 >> .chips .chip.bike svg") == ["cargo-bike"]


def test_screenshot_two_bikes_dark(browser):
    page = _page(browser, _plan(["cargo_bike", "stadtrad"], {"from": "Dock Nord", "to": "Dock Sued"}), dark=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); }""")
    page.locator(".opt").first.click()
    if os.environ.get("HM_SHOT_DIR"):
        page.locator(".opt").first.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_two_bikes.png")
