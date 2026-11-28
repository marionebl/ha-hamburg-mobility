"""Transfer markers exist for the selected option only; grey routes get none (counted, not just checked for visibility)."""
from test_gm_style import PLAN, _card, _page, browser  # noqa: F401

# transfers (boundaries between legs) per option in PLAN: 3, 1, 1, 2
TRANSFERS = [3, 1, 1, 2]


def _leaflet_count(page):
    return page.evaluate("""() => { let n = 0; window.view.map.eachLayer((l) => {
        if (l instanceof L.CircleMarker && l.options.fillColor === "#fff") n++;
        else if (l instanceof L.Marker && !l.options.hmPin && l.options.icon && l.options.icon.options.iconUrl.startsWith("data:image/svg")) n++; }); return n; }""")


def _google_count(page):
    return page.evaluate("""() => __g.markers.filter((m) => m.m && !m.o.hmPin && m.o.icon && (m.o.icon.url || m.o.icon.fillColor === '#fff')).length""")


def test_leaflet_markers_only_for_the_selected_option_and_they_move_with_it(browser):
    page = _page(browser, PLAN)
    assert _leaflet_count(page) == TRANSFERS[0]
    for i in (1, 3, 2, 0):
        _card(page, i).click(position={"x": 20, "y": 10})
        assert _leaflet_count(page) == TRANSFERS[i], i


def test_google_markers_only_for_the_selected_option_and_they_move_with_it(browser):
    page = _page(browser, PLAN, google=True)
    assert _google_count(page) == TRANSFERS[0]
    first_line = {1: 4, 2: 6, 3: 8, 0: 0}  # first route of each option in the stub's line list
    for i in (1, 3, 2, 0):
        page.evaluate("(k) => __g.lines[k].h.click()", first_line[i]) if i != 0 else _card(page, 0).click(position={"x": 20, "y": 10})
        assert _google_count(page) == TRANSFERS[i], i
