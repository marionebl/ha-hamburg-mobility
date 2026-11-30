"""Edit, Save trip and Comment of an open card sit in one row, on desktop and phone widths."""
from test_book import _panel, _q
from test_gm_style import PLAN, browser  # noqa: F401
from test_edit_ui import _plan


def _tops(page):
    return _q(page, ".opt.open .opt-actions button").evaluate_all("(bs) => bs.map((b) => [b.textContent.trim(), Math.round(b.getBoundingClientRect().top)])")


def test_edit_save_and_comment_share_one_row(browser):
    for width in (1512, 390):
        page = _panel(browser, plan=_plan(), mode="ok")
        page.set_viewport_size({"width": width, "height": 900})
        _q(page, ".opt").first.click(position={"x": 20, "y": 10})
        tops = _tops(page)
        assert [t[0] for t in tops] == ["Edit", "Save trip", "Comment"], tops
        assert len({t[1] for t in tops}) == 1, (width, tops)  # one row
        _q(page, ".opt.open .fb-controls button").click()  # the comment form opens below, the row stays intact
        assert _q(page, ".opt.open .fb-form textarea").is_visible()
