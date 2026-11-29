"""Deep link to the bahn.de booking search for the DB rail part of an option."""
from datetime import datetime, timedelta

import pytest

from hm_core import Leg, Option, Place
from hm_core.db_booking import attach_db_booking, build_url, nearest_station, rail_span
from hm_core.rules import BERLIN

T0 = datetime(2026, 12, 23, 9, 45, tzinfo=BERLIN)
HH = Place("Hamburg Hbf", 53.553, 10.006)
ESSEN = Place("Essen Hbf", 51.451, 7.014)
NUE = Place("Nürnberg Hbf", 49.446, 11.082)
ORTE_HAMBURG = [
    {"name": "Hamburg Hbf", "id": "A=1@O=Hamburg Hbf@X=10006909@Y=53552733@U=80@L=8002549@B=1@p=1@", "extId": "8002549", "type": "ST"},
    {"name": "Hamburg", "id": "A=1@O=Hamburg@X=10@Y=53@U=80@L=8000000@", "extId": "8000000", "type": "ST"},
]
ORTE_ESSEN = [
    {"name": "Essen Hbf", "id": "A=1@O=Essen Hbf@X=7014793@Y=51451355@U=80@L=8000098@B=1@p=1@", "extId": "8000098", "type": "ST"},
]
ORTE_NUE = [
    {"name": "Nürnberg Hbf", "id": "A=1@O=Nürnberg Hbf@X=11082989@Y=49445616@U=80@L=8000284@B=1@p=1@", "extId": "8000284", "type": "ST"},
]


def leg(cat, start_min, mins, a, b):
    s = T0 + timedelta(minutes=start_min)
    return Leg(mode="X", category=cat, start=s, end=s + timedelta(minutes=mins), duration_s=mins * 60, distance_m=1000.0,
               from_place=a, to_place=b)


def option(*legs):
    return Option(id="transit-1", strategy="transit", legs=list(legs), start=legs[0].start, end=legs[-1].end,
                  duration_s=0, transfers=0)


A, B, C, D = (Place(n, 53.0, 10.0) for n in ("A", "B", "C", "D"))


def test_ice_with_regional_and_short_walk_is_one_span():
    o = option(leg("s_bahn", 0, 10, A, B), leg("long_distance", 15, 120, B, C), leg("walk", 135, 8, C, C),
               leg("regional_rail", 145, 30, C, D), leg("bus", 180, 10, D, D))
    assert rail_span(o) == (1, 3)


def test_regional_before_ice_is_included():
    o = option(leg("regional_rail", 0, 30, A, B), leg("long_distance", 35, 120, B, C))
    assert rail_span(o) == (0, 1)


def test_transit_only_option_has_no_span():
    assert rail_span(option(leg("s_bahn", 0, 10, A, B), leg("regional_rail", 12, 30, B, C), leg("bus", 45, 5, C, D))) is None


def test_long_walk_breaks_the_chain():
    o = option(leg("regional_rail", 0, 30, A, B), leg("walk", 30, 11, B, B), leg("long_distance", 45, 120, B, C))
    assert rail_span(o) == (2, 2)


def test_url_for_hamburg_to_essen_exact():
    from hm_core.db_booking import Station
    url = build_url("Hamburg Hbf", "Essen Hbf", T0.replace(tzinfo=None), 2,
                    Station(ORTE_HAMBURG[0]["id"], "8002549"), Station(ORTE_ESSEN[0]["id"], "8000098"))
    assert url == (
        "https://www.bahn.de/buchung/fahrplan/suche#sts=true&so=Hamburg%20Hbf&zo=Essen%20Hbf&kl=2"
        "&r=13%3A16%3AKLASSENLOS%3A2"
        "&soid=A%3D1%40O%3DHamburg%20Hbf%40X%3D10006909%40Y%3D53552733%40U%3D80%40L%3D8002549%40B%3D1%40p%3D1%40"
        "&zoid=A%3D1%40O%3DEssen%20Hbf%40X%3D7014793%40Y%3D51451355%40U%3D80%40L%3D8000098%40B%3D1%40p%3D1%40"
        "&sot=ST&zot=ST&soei=8002549&zoei=8000098&hd=2026-12-23T09%3A45%3A00&hza=D&ar=false&s=true&d=false"
        "&hz=%5B%5D&fm=false&bp=false")


def test_umlaut_name_is_percent_encoded():
    url = build_url("Nürnberg Hbf", "Hamburg Hbf", T0.replace(tzinfo=None), 1)
    assert "so=N%C3%BCrnberg%20Hbf&zo=Hamburg%20Hbf" in url


@pytest.mark.parametrize("name, lat, lon, eva", [
    ("Hamburg Hbf", 53.552734, 10.006909, "8002549"),
    ("Essen Hbf", 51.451595, 7.013974, "8000098"),
    ("Nürnberg Hbf", 49.4456, 11.0830, "8000284"),
    ("Dortmund Hbf", 51.5179, 7.4593, "8000080"),
])
def test_nearest_station_finds_the_main_station(name, lat, lon, eva):
    st = nearest_station(lat, lon, name)
    assert st and st.ext_id == eva and f"L={eva}@" in st.id and st.id.startswith(f"A=1@O={name}@X=")


def test_exact_name_beats_a_closer_prefix_match():
    # a point nearer to "Hamburg Hbf (S-Bahn)" still gets the Hbf when the leg says "Hamburg Hbf"
    assert nearest_station(53.55278, 10.00780, "Hamburg Hbf").ext_id == "8002549"
    assert nearest_station(53.55278, 10.00780, "Hamburg Hbf (S-Bahn)").ext_id == "8098549"


def test_hafas_id_has_microdegree_coordinates():
    st = nearest_station(53.552734, 10.006909, "Hamburg Hbf")
    assert st.id == "A=1@O=Hamburg Hbf@X=10006910@Y=53552730@U=80@L=8002549@"  # table coords are rounded to 5 decimals


def test_place_two_km_from_any_station_gets_none():
    assert nearest_station(53.0, 10.0, "Nowhere") is None  # open country south of Hamburg
    assert nearest_station(53.5700, 10.0300, "Hamburg Hbf") is None  # about 2.5 km from the Hbf


def test_url_for_hamburg_to_essen_from_the_table():
    url = build_url("Hamburg Hbf", "Essen Hbf", T0.replace(tzinfo=None), 2,
                    nearest_station(53.552734, 10.006909, "Hamburg Hbf"), nearest_station(51.451595, 7.013974, "Essen Hbf"))
    assert "&soid=" in url and "L%3D8002549%40" in url.split("&soid=")[1].split("&")[0]
    assert "L%3D8000098%40" in url.split("&zoid=")[1].split("&")[0]
    assert "soei=8002549&zoei=8000098" in url


async def test_attach_resolves_stations_from_the_table_without_network():
    o = option(leg("long_distance", 0, 180, HH, ESSEN))
    await attach_db_booking([o], 2)
    b = o.db_booking
    assert b["from"] == "Hamburg Hbf" and b["to"] == "Essen Hbf" and b["departure"] == "2026-12-23T09:45:00"
    assert "soid=A%3D1%40O%3DHamburg%20Hbf%40X%3D" in b["url"] and "soei=8002549&zoei=8000098" in b["url"]
    assert "KLASSENLOS%3A2" in b["url"] and "hd=2026-12-23T09%3A45%3A00" in b["url"]


async def test_attach_skips_options_without_rail():
    o = option(leg("s_bahn", 0, 10, A, B))
    await attach_db_booking([o], 1)
    assert o.db_booking is None


async def test_unresolved_station_gives_no_link():
    for a, b in ((HH, Place("Feld", 53.0, 10.0)), (Place("Feld", 53.0, 10.0), ESSEN)):
        o = option(leg("long_distance", 0, 180, a, b))
        await attach_db_booking([o], 1)
        assert o.db_booking is None
