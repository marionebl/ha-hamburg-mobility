"""plan_trip with a "place:<id>" destination resolves through Place Details (Places API New)."""
import pytest

from conftest import fixture

KEY = "AIza-SERVER-SECRET"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
DETAILS = "https://places.googleapis.com/v1/places/ChIJ-abc_1"
PLAN = dict(origin="zone.home", destination="place:ChIJ-abc_1", when="2026-12-05T07:30:00")


def _gets(m):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == "GET" and str(u).startswith(DETAILS) for c in calls]


async def test_plan_trip_resolves_a_place_id_with_place_details(hass, setup, call, api):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.get(DETAILS, payload={"displayName": {"text": "Cafe Muster"}, "location": {"latitude": 53.559, "longitude": 9.806}}, repeat=True)
    await setup({"google_server_api_key": KEY})
    res = await call("plan_trip", **PLAN, profile="alone")
    assert res["destination"]["name"] == "Cafe Muster" and abs(res["destination"]["lat"] - 53.559) < 1e-6
    sent = _gets(api)
    assert len(sent) == 1 and sent[0]["headers"]["X-Goog-FieldMask"] == "displayName,location,types" and sent[0]["headers"]["X-Goog-Api-Key"] == KEY
