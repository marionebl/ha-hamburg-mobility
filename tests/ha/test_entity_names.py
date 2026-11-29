"""Entities used as places keep their friendly name (a zone shows as its name, not as coordinates)."""


async def test_zone_destination_keeps_its_name(hass, setup, call):
    await setup()
    hass.states.async_set("zone.pool", "0", {"latitude": 53.5709, "longitude": 9.9640, "radius": 50, "friendly_name": "Pool"})
    res = await call("plan_trip", origin="zone.home", destination="zone.pool", when="2026-12-05T10:00:00", profile="alone")
    assert res["destination"]["name"] == "Pool"
    assert res["origin"]["name"] == hass.states.get("zone.home").name


async def test_empty_origin_is_named_home(hass, setup, call):
    await setup()
    res = await call("plan_trip", destination="Blankenese", when="2026-12-05T10:00:00", profile="alone")
    assert res["origin"]["name"] == hass.states.get("zone.home").name


async def test_sharing_nearby_accepts_a_zone_location(hass, setup, call):
    await setup()
    hass.states.async_set("zone.pool", "0", {"latitude": 53.5709, "longitude": 9.9640, "radius": 50, "friendly_name": "Pool"})
    res = await call("sharing_nearby", location="zone.pool", radius_m=500, kinds=["cambio"])
    assert res["location"] == {"lat": 53.5709, "lon": 9.964}
