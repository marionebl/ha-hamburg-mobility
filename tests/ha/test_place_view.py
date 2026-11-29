"""GET /api/hamburg_mobility/place?id=: the name of a clicked map POI, from the cached Place Details call."""
from conftest import fixture

KEY = "AIza-SERVER-SECRET"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
DETAILS = "https://places.googleapis.com/v1/places/ChIJ-poi_1"


def _gets(m):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == "GET" and str(u).startswith(DETAILS) for c in calls]


async def test_returns_the_label_and_the_second_request_is_cached(hass, setup, api, hass_client):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.get(DETAILS, payload={"displayName": {"text": "Museum Beispiel"}, "location": {"latitude": 53.55, "longitude": 9.99},
                                  "types": ["swimming_pool", "point_of_interest"]}, repeat=True)
    await setup({"google_server_api_key": KEY})
    client = await hass_client()
    for _ in range(2):
        resp = await client.get("/api/hamburg_mobility/place?id=ChIJ-poi_1")
        assert resp.status == 200 and await resp.json() == {"label": "Museum Beispiel", "types": ["swimming_pool", "point_of_interest"]}
    assert len(_gets(api)) == 1  # the planner's later place_details lookup hits the same cache


async def test_errors_without_a_key_or_for_a_bad_id(hass, setup, api, hass_client):
    await setup()
    client = await hass_client()
    assert (await client.get("/api/hamburg_mobility/place?id=ChIJ-poi_1")).status == 404


async def test_a_malformed_id_is_refused_and_needs_login(hass, setup, api, hass_client, hass_client_no_auth):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    await setup({"google_server_api_key": KEY})
    client = await hass_client()
    assert (await client.get("/api/hamburg_mobility/place?id=../x")).status == 400
    assert not _gets(api)
    anon = await hass_client_no_auth()
    assert (await anon.get("/api/hamburg_mobility/place?id=ChIJ-poi_1")).status == 401
