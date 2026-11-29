"""'Book on bahn.de' link in the option detail, with a hint when the party has children."""
import pytest

from test_book import _panel, _q  # noqa: F401
from test_gm_style import PLAN, P, _leg, _option, browser  # noqa: F401

URL = "https://www.bahn.de/buchung/fahrplan/suche#sts=true&so=Hamburg%20Hbf&zo=Essen%20Hbf&kl=2"
ADA = {"name": "Ada", "kind": "adult", "icon": "adult-tall"}
CLEO = {"name": "Cleo", "kind": "booster", "icon": "child"}


def _plan(party=None):
    ice = _option(0, "transit", [_leg("long_distance", 120, P[0], P[4], "Hamburg Hbf", "Essen Hbf", 600, line="ICE 1")], "ICE 1")
    ice["db_booking"] = {"url": URL, "from": "Hamburg Hbf", "to": "Essen Hbf", "departure": "2026-12-05T10:00:00"}
    local = _option(1, "transit", [_leg("u_bahn", 20, P[0], P[1], "A", "B", 600, line="U1")], "U1")
    return dict(PLAN, options=[ice, local], party=party)


def _open(page, i):
    page.locator("hamburg-mobility-panel .opt").nth(i).click()


def test_link_opens_bahn_de_in_a_new_tab(browser):
    page = _panel(browser, plan=_plan(["Ada"]), members=[ADA, CLEO])
    _open(page, 0)
    link = _q(page, ".opt .db-book")
    assert link.count() == 1 and link.inner_text().strip() == "Book on bahn.de"
    assert link.get_attribute("href") == URL
    assert link.get_attribute("target") == "_blank" and "noopener" in link.get_attribute("rel")
    assert _q(page, ".db-book-hint").count() == 0  # adults only
    page.close()


def test_hint_for_children(browser):
    page = _panel(browser, plan=_plan(["Ada", "Cleo"]), members=[ADA, CLEO])
    _open(page, 0)
    assert _q(page, ".db-book-hint").inner_text().strip() == "Children: add them on bahn.de"
    page.close()


def test_option_without_booking_has_no_link(browser):
    page = _panel(browser, plan=_plan(["Ada", "Cleo"]), members=[ADA, CLEO])
    _open(page, 1)
    assert _q(page, ".opt").nth(1).locator(".db-book").count() == 0
    page.close()
