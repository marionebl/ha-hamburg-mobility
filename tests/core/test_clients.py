import re

import aiohttp
import pytest
from aioresponses import aioresponses
from hm_core import CLASS_PROFILES, CambioClient, GbfsClient, TransitousClient
from hm_core.geo import decode_polyline
from hm_core.transitous import categorize

PLAN = re.compile(r"https://api\.transitous\.org/api/v6/plan.*")
GEOCODE = re.compile(r"https://api\.transitous\.org/api/v1/geocode.*")


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


def test_polyline_precision_6():
    # Encoded example from the Google docs, precision 5: (38.5,-120.2),(40.7,-120.95),(43.252,-126.453)
    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5)
    assert pts == [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]


def test_categorize():
    assert categorize("SUBWAY", "U3", "Hochbahn U-Bahn") == "u_bahn"
    assert categorize("SUBURBAN", "S1", None) == "s_bahn"
    assert categorize("REGIONAL_RAIL", "A2", "AKN Eisenbahn GmbH") == "a_bahn"  # real MOTIS output
    assert categorize("REGIONAL_RAIL", "RE8", "DB Regio AG Nord") == "regional_rail"
    assert categorize("LONG_DISTANCE", "ICE 1", None) == "long_distance"
    assert categorize("BUS", "5", None) == "bus"
    assert categorize("FERRY", "62", None) == "ferry"


async def test_plan_parses_real_response(session, fixture):
    with aioresponses() as m:
        m.get(PLAN, payload=fixture("plan_bike_transit.json"))
        from hm_core import Place
        res = await TransitousClient(session).plan(Place("A", 53.58, 9.97), Place("B", 53.55, 9.80),
                                                   __import__("datetime").datetime(2026, 12, 1, 7, 30),
                                                   pre_modes="BIKE", post_modes="BIKE")
    legs = res.itineraries[0]
    assert [l.category for l in legs] == ["bike", "s_bahn", "bike"]
    assert legs[0].from_place.name == "A" and legs[-1].to_place.name == "B"  # START/END replaced
    assert legs[1].line == "S1" and legs[1].distance_m > 1000  # computed from geometry
    assert len(legs[1].geometry) > 50 and 53 < legs[1].geometry[0][0] < 54 and 9 < legs[1].geometry[0][1] < 11
    assert legs[1].start.tzname() == "CET" and legs[1].start.hour == 7  # 06:53Z -> 07:53 Berlin
    (req,) = [k for k in m.requests if k[0] == "GET"]
    q = req[1].query
    assert q["time"] == "2026-12-01T06:30:00Z" and q["preTransitModes"] == "BIKE"


async def test_plan_carries_line_colours_and_stop_counts(session, fixture):
    with aioresponses() as m:
        m.get(PLAN, payload=fixture("plan_transit.json"))
        from hm_core import Place
        res = await TransitousClient(session).plan(Place("A", 53.58, 9.97), Place("B", 53.55, 9.80),
                                                   __import__("datetime").datetime(2026, 12, 1, 7, 30))
    legs = {l.line: l for l in res.itineraries[0] if l.line}
    u3 = legs["U3"].to_dict()
    assert (u3["route_color"], u3["route_text_color"], u3["stops"]) == ("ffdc01", "000000", 5)  # 4 intermediates + alighting
    assert legs["105"].to_dict()["route_color"] is None  # the feed gives this bus no colour
    walk = next(l for l in res.itineraries[0] if l.category == "walk")
    assert walk.to_dict()["stops"] is None


async def test_user_agent_contains_contact(session, fixture):
    with aioresponses() as m:
        m.get(GEOCODE, payload=fixture("geocode_hoheluft.json"))
        await TransitousClient(session, contact="me@example.org").geocode("Hoheluftbrücke")
        (call,) = m.requests.values()
    ua = call[0].kwargs["headers"]["User-Agent"]
    assert ua.startswith("ha-hamburg-mobility/0.1") and "me@example.org" in ua


async def test_geocode_hamburg_bias_and_cache(session, fixture):
    with aioresponses() as m:
        m.get(GEOCODE, payload=fixture("geocode_hoheluft.json"))
        c = TransitousClient(session)
        first = await c.geocode("Hoheluftbrücke")
        again = await c.geocode("hoheluftbrücke ")
        (req,) = [k for k in m.requests]
        assert len(m.requests[req]) == 1  # second call served from cache
    assert first == again and first[0].name == "Hoheluftbrücke"
    assert 53.5 < first[0].lat < 53.6
    assert req[1].query["place"] == "53.55,10.0"


async def test_stoptimes(session, fixture):
    with aioresponses() as m:
        m.get(re.compile(r".*/v6/stoptimes.*"), payload=fixture("stoptimes_hoheluft.json"))
        deps = await TransitousClient(session).stoptimes("de-DELFI_de:02000:90908:1:909018", 3)
    assert deps and deps[0].line and deps[0].category in ("bus", "u_bahn")
    assert deps[0].to_dict()["departure"].startswith("2026-12-01T11:")  # 10:30Z


async def test_cambio_parse_cache_and_nearby(session, fixture):
    url = "https://cwapi.cambio-carsharing.com/pub/HAM/stations"
    raw = fixture("cambio_stations.json")
    with aioresponses() as m:
        m.get(url, payload=raw)
        c = CambioClient(session)
        stations = await c.stations()
        await c.stations()
        assert len(m.requests[("GET", __import__("yarl").URL(url))]) == 1  # 24 h cache
    assert len(stations) == 77
    assert sum(1 for s in stations if not s.classes) >= 2  # missing/empty vehicleClasses tolerated
    near = await CambioClient(session).nearby(53.5825, 9.9765, 1500)  # cached
    assert near and near == sorted(near, key=lambda x: x["distance_m"])
    assert all(n["distance_m"] <= 1500 for n in near)


async def test_cambio_missing_vehicle_classes_key(session):
    raw = [{"id": "1", "name": "A", "geoposition": {"latitude": 53.5, "longitude": 10.0}, "vehicleCount": 2}]
    with aioresponses() as m:
        m.get("https://cwapi.cambio-carsharing.com/pub/HAM/stations", payload=raw)
        (s,) = await CambioClient(session).stations()
    assert s.classes == []


def test_every_real_cambio_class_has_a_mapping(fixture):
    names = {c["displayName"] for s in fixture("cambio_stations.json") for c in s.get("vehicleClasses", [])}
    assert names <= set(CLASS_PROFILES), names - set(CLASS_PROFILES)
    assert CLASS_PROFILES["M Transporter M"].cargo_bike and not CLASS_PROFILES["M Kombi"].cargo_bike


async def test_gbfs_v3_getaround(session, fixture):
    base = "https://getaround.com/gbfs/v3/hamburg/"
    with aioresponses() as m:
        m.get(base + "gbfs", payload=fixture("getaround_gbfs.json"))
        for f in ("vehicle_status", "vehicle_types"):
            m.get(base + f, payload=fixture(f"getaround_{f}.json"), repeat=True)
        c = GbfsClient(session, base + "gbfs")
        vehicles = await c.vehicles()
        assert vehicles and vehicles[0].form_factor == "car" and vehicles[0].seats
        near = await c.nearby(vehicles[0].lat, vehicles[0].lon, 200)
    assert near[0]["kind"] == "vehicle" and near[0]["distance_m"] <= 200


async def test_gbfs_v2_stadtrad_handwritten_fixture_with_headers(session, fixture):
    """StadtRAD is untested live (no DB API key); this fixture is hand-written from the GBFS 2.3 spec."""
    base = "https://apis.deutschebahn.com/db-api-marketplace/apis/shared-mobility-gbfs/v2/de/StadtRadHamburg/"
    fx = fixture("stadtrad_gbfs_v2_handwritten.json")
    with aioresponses() as m:
        m.get(base + "gbfs", payload=fx["gbfs"], repeat=True)
        m.get(base + "station_information", payload=fx["station_information"], repeat=True)
        m.get(base + "station_status", payload=fx["station_status"], repeat=True)
        c = GbfsClient(session, base + "gbfs", headers={"DB-Client-Id": "id", "DB-Api-Key": "key"})
        stations = await c.stations()
        near = await c.nearby(53.5825, 9.9765, 1000)
        sent = next(iter(m.requests.values()))[0].kwargs["headers"]
    assert sent["DB-Api-Key"] == "key" and sent["DB-Client-Id"] == "id"
    assert stations[0].name == "Hoheluftbrücke" and stations[0].vehicles_available == 7
    assert [n["id"] for n in near] == ["s1"]  # s2 is far away


async def test_gbfs_static_feeds_are_cached_so_stadtrad_stays_in_the_free_plan(session, fixture):
    """DB API Marketplace Free-Plan: 1,000 calls per day. Only station_status may be fetched per poll."""
    base = "https://apis.deutschebahn.com/db-api-marketplace/apis/shared-mobility-gbfs/v2/de/StadtRadHamburg/"
    fx = fixture("stadtrad_gbfs_v2_handwritten.json")
    with aioresponses() as m:
        for f in ("gbfs", "station_information", "station_status"):
            m.get(base + f, payload=fx[f], repeat=True)
        c = GbfsClient(session, base + "gbfs")
        for _ in range(3):
            await c.stations()
        calls = {str(k[1]).rsplit("/", 1)[1]: len(v) for k, v in m.requests.items()}
    assert calls == {"gbfs": 1, "station_information": 1, "station_status": 3}


def test_stadtrad_polling_fits_the_free_plan():
    from datetime import timedelta
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location(
        "hm_const", pathlib.Path(__file__).parents[2] / "custom_components/hamburg_mobility/const.py")
    const = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(const)
    polls = timedelta(days=1) / const.STADTRAD_INTERVAL
    # one station_status per poll, discovery and station list once a day; half the plan leaves room for restarts
    assert polls + 2 <= 500
