"""Quick "Save as area" in the pin popup: creates a passive zone through the host's createZone."""
from test_gm_style import DATA, PLAN, _page, browser  # noqa: F401


def _mount(browser, fail=False):
    page = _page(browser, PLAN)
    page.evaluate("""([data, fail]) => {
      document.getElementById('app').replaceChildren();
      window.zones = [];
      window.view = HmMap.mount(document.getElementById('app'), window.L, { planTrip: async () => ({ notes: [] }),
        createZone: async (z) => { if (fail) throw new Error('no admin'); window.zones.push(z); } });
      window.view.update(data);
    }""", [dict(DATA, plan=PLAN), fail])
    page.evaluate("() => { const m = [...document.querySelectorAll('.leaflet-marker-icon')].find((e) => e.title === 'Destination'); m.click(); }")
    return page


def test_save_as_area_creates_a_zone_with_the_edited_name(browser):
    page = _mount(browser)
    page.locator(".pin-save").dispatch_event("click")
    page.fill(".pin-name", "Climbing hall")
    page.locator(".pin-ok").dispatch_event("click")
    page.wait_for_selector(".pin-done")
    assert page.evaluate("window.zones.map((z) => z.name)") == ["Climbing hall"]
    assert "Climbing hall" in page.inner_text(".pin-done")


def test_save_error_is_shown_and_can_be_retried(browser):
    page = _mount(browser, fail=True)
    page.locator(".pin-save").dispatch_event("click")
    page.locator(".pin-ok").dispatch_event("click")
    page.wait_for_function("document.querySelector('.pin-pop .err').textContent.includes('no admin')")
    assert not page.is_disabled(".pin-ok")
