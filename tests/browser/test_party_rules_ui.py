"""Folded party + modes row, and the party picked by destination rules (invented names, zones and place ids)."""
import os

from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401

MEMBERS = [{"name": "Ada", "kind": "adult", "icon": "adult-tall"}, {"name": "Ben", "kind": "adult", "icon": "adult-small"},
           {"name": "Cleo", "kind": "booster", "icon": "child"}, {"name": "Dov", "kind": "seat", "icon": "toddler"}]
RULES = [{"key": "zone.school", "members": ["Cleo"]}, {"key": "type:swimming_pool", "members": ["Cleo", "Dov"]}]
ZONES = [{"id": "zone.school", "name": "School", "lat": 53.6, "lon": 9.99, "icon": "mdi:school"},
         {"id": "zone.cafe", "name": "Cafe", "lat": 53.58, "lon": 9.97, "icon": "mdi:coffee"}]


def _data(**kw):
    return dict(DATA, party_members=MEMBERS, party_rules=RULES, **kw)


def _party(page):
    return page.eval_on_selector_all(".member.on .nm", "els => els.map((e) => e.textContent)")


def _go(browser, user="Ada", google=False, folded=False):
    page = _page(browser, PLAN, data=_data(), user=user, google=google, folded=folded)
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    page.evaluate("window.sentAll = []")
    return page


def _choose_zone(page, typed, label):
    page.fill("input[name=destination]", "")
    page.locator("input[name=destination]").press_sequentially(typed)
    page.locator(".sugg-item", has_text=label).first.click()


def test_party_and_modes_are_folded_into_one_summary_row_by_default(browser):
    page = _go(browser, folded=True)
    assert page.locator(".pm-body").is_hidden() and page.locator(".member").first.is_hidden() and page.locator(".mode-box").first.is_hidden()
    assert page.locator(".pm-sum").inner_text().strip() == "Ada · All modes"
    assert page.locator(".pm-sum .figs svg").count() == 1 and page.locator(".pm-sum .figs svg").get_attribute("data-figure") == "adult-tall"
    assert page.locator(".pm-sum").get_attribute("aria-expanded") == "false"
    page.click(".pm-sum")
    assert page.locator(".member").first.is_visible() and page.locator(".mode-box").first.is_visible() and page.locator(".pm-sum").get_attribute("aria-expanded") == "true"
    page.locator(".member", has_text="Cleo").click()
    page.locator(".mode-box[data-mode=bus]").click(); page.locator(".mode-box[data-mode=ferry]").click()
    assert page.locator(".pm-sum").inner_text().strip() == "Ada, Cleo · 6 of 8 modes" and page.locator(".pm-sum .figs svg").count() == 2
    page.click(".pm-sum")
    assert page.locator(".pm-body").is_hidden()
    assert page.locator(".pm-sum").inner_text().strip() == "Ada, Cleo · 6 of 8 modes"


def test_the_fold_state_is_remembered(browser):
    page = _go(browser, folded=True)
    page.evaluate("""() => { const m = {}; Object.defineProperty(window, "localStorage", { configurable: true,
      value: { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; } } }); }""")
    page.click(".pm-sum")
    page.evaluate("""() => { const host = document.createElement('div'); host.id = 'second'; document.body.append(host);
      HmMap.mount(host, window.L, { planTrip: async () => ({}) }); }""")
    assert page.locator("#second .pm-body").is_visible()
    page.click("#second .pm-sum")
    page.evaluate("""() => { const host = document.createElement('div'); host.id = 'third'; document.body.append(host); HmMap.mount(host, window.L, { planTrip: async () => ({}) }); }""")
    assert page.locator("#third .pm-body").is_hidden()


def test_a_zone_rule_sets_the_party_to_the_user_plus_the_rule_members_with_one_replan(browser):
    page = _go(browser)
    assert _party(page) == ["Ada"]
    _choose_zone(page, "sch", "School")
    assert _party(page) == ["Ada", "Cleo"]
    chip = page.locator(".party-chip")
    assert chip.is_visible() and "Party set by destination" in chip.inner_text() and "undo" in chip.inner_text()
    page.wait_for_timeout(1100)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["destination"] == "zone.school" and sent[0]["party"] == ["Ada", "Cleo"]  # destination and party: one change
    page.locator(".party-chip").wait_for(state="hidden", timeout=7000)  # the chip goes after 5 s


def test_a_zone_without_a_rule_leaves_the_party_alone(browser):
    page = _go(browser)
    _choose_zone(page, "caf", "Cafe")
    assert _party(page) == ["Ada"] and page.locator(".party-chip").is_hidden()


def test_an_adult_is_always_included(browser):
    page = _go(browser, user="Cleo")  # the signed-in user is a child
    assert _party(page) == ["Cleo"]
    page.locator(".member", has_text="Cleo").click()  # (a child alone is invalid) pick Dov by hand, then the rule runs
    _choose_zone(page, "sch", "School")
    assert _party(page) == ["Ada", "Cleo"]  # Cleo (user + rule) plus the first adult


def test_a_place_type_rule_matches_a_clicked_place(browser):
    page = _go(browser, google=True)
    page.evaluate("window.placeTypes = { pool1: ['swimming_pool', 'point_of_interest'], shop1: ['store'] }")
    page.evaluate("""() => { __g.map.h.click({ placeId: 'pool1', latLng: { lat: () => 53.6, lng: () => 9.9 }, stop: () => {} }); }""")
    page.wait_for_function("document.querySelector('input[name=destination]').value === 'Museum pool1'")
    assert _party(page) == ["Ada", "Cleo", "Dov"] and page.locator(".party-chip").is_visible()
    page.fill("input[name=destination]", "")
    page.evaluate("""() => { __g.map.h.click({ placeId: 'shop1', latLng: { lat: () => 53.6, lng: () => 9.9 }, stop: () => {} }); }""")
    page.wait_for_function("document.querySelector('input[name=destination]').value === 'Museum shop1'")
    assert _party(page) == ["Ada", "Cleo", "Dov"]  # no rule for stores: the party stays as it was


def test_a_place_type_rule_matches_a_typeahead_suggestion(browser):
    page = _go(browser)
    page.evaluate("window.suggestions = [{ label: 'Stadtbad Muster', secondary: 'Beispielweg 1', value: 'place:abc', types: ['swimming_pool'] }]")
    page.fill("input[name=destination]", "")
    page.locator("input[name=destination]").press_sequentially("sta")
    page.locator(".sugg-item", has_text="Stadtbad").first.click()
    assert _party(page) == ["Ada", "Cleo", "Dov"]


def test_undo_restores_the_previous_party_as_one_change(browser):
    page = _go(browser)
    page.locator(".member", has_text="Ben").click()
    page.wait_for_timeout(900); page.evaluate("window.sentAll = []")
    _choose_zone(page, "sch", "School")
    assert _party(page) == ["Ada", "Cleo"]  # the user plus the rule's members: Ben is dropped
    page.wait_for_timeout(900); page.evaluate("window.sentAll = []")
    page.click(".party-undo")
    assert _party(page) == ["Ada", "Ben"] and page.locator(".party-chip").is_hidden()
    page.wait_for_timeout(1100)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["party"] == ["Ada", "Ben"]


def test_a_hand_change_blocks_the_auto_change_until_the_next_destination_change(browser):
    page = _page(browser, PLAN, data=dict(DATA, party_members=MEMBERS, party_rules=[]), user="Ada")
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    _choose_zone(page, "sch", "School")  # no rules yet: nothing happens
    assert _party(page) == ["Ada"]
    page.locator(".member", has_text="Ben").click()  # by hand
    page.evaluate("(d) => window.view.update(d)", _data(plan=PLAN))  # the rules arrive later
    assert _party(page) == ["Ada", "Ben"]  # blocked: the user changed the party after the last destination change
    _choose_zone(page, "sch", "School")  # the next destination change
    assert _party(page) == ["Ada", "Cleo"]


def test_late_rules_apply_when_the_party_was_not_touched(browser):
    page = _page(browser, PLAN, data=dict(DATA, party_members=MEMBERS, party_rules=[]), user="Ada")
    page.evaluate("(z) => window.view.setZones(z)", ZONES)
    _choose_zone(page, "sch", "School")
    page.evaluate("(d) => window.view.update(d)", _data(plan=PLAN))
    assert _party(page) == ["Ada", "Cleo"]


def test_screenshot_folded_row_and_chip_dark(browser):
    page = _go(browser, folded=True)
    page.evaluate("""() => { const hm = document.querySelector('.hm'); hm.style.setProperty('--card-background-color', '#1c1c1c'); hm.style.setProperty('--primary-text-color', '#e1e1e1');
      hm.style.setProperty('--secondary-text-color', '#9b9b9b'); hm.style.setProperty('--divider-color', 'rgba(255,255,255,.3)'); }""")
    _choose_zone(page, "sch", "School")
    if os.environ.get("HM_SHOT_DIR"):
        page.locator("form.trip").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_party_fold.png")


def _summary_names(page):
    return page.locator(".pm-sum .txt").inner_text().split(" · ")[0]


def _pick(page, names):
    for n in ("Ada", "Ben", "Cleo", "Dov"):
        on = page.locator(".member", has_text=n).evaluate("e => e.classList.contains('on')")
        if on != (n in names):
            page.locator(".member", has_text=n).click()


def test_party_summary_shortens_one_adult_plus_all_kids_to_adult_and_kids(browser):
    page = _go(browser, folded=True)
    page.click(".pm-sum")
    for names, text in ((["Ada", "Cleo", "Dov"], "Ada & Kids"), (["Ben", "Cleo", "Dov"], "Ben & Kids"), (["Ada", "Cleo"], "Ada, Cleo"),
                        (["Ada", "Ben", "Cleo", "Dov"], "Family"), (["Ada", "Ben", "Cleo"], "Ada, Ben, Cleo"), (["Ada"], "Ada"), (["Cleo", "Dov", "Ada"], "Ada & Kids")):
        _pick(page, names)
        assert _summary_names(page) == text, (names, text)


def test_plan_title_uses_the_same_short_form(browser):
    data = _data()
    page = _page(browser, dict(PLAN, party=["Ada", "Cleo", "Dov"]), data=data, user="Ada")
    assert "(Ada & Kids)" in page.locator(".list-head ~ .meta").first.inner_text()
    page = _page(browser, dict(PLAN, party=["Ada", "Ben", "Cleo", "Dov"]), data=data, user="Ada")
    assert "(Family)" in page.locator(".list-head ~ .meta").first.inner_text()
    page = _page(browser, dict(PLAN, party=["Ben", "Dov"]), data=data, user="Ada")
    assert "(Ben, Dov)" in page.locator(".list-head ~ .meta").first.inner_text()
