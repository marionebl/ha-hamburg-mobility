"""party_members option, plan_trip `party` and the map endpoint."""
import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError

MEMBERS = "Ada=adult, Ben=adult, Cleo=booster, Dov=seat"  # invented names
PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")


async def _options(hass, entry, value):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(result["flow_id"], {"party_members": value})


async def test_options_flow_accepts_valid_members(hass, setup):
    entry = await setup()
    result = await _options(hass, entry, MEMBERS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["party_members"] == MEMBERS


@pytest.mark.parametrize("value,code", [("Ada=grown", "invalid_party_kind"), ("Ada=adult, ada=seat", "duplicate_party_name"),
                                        ("=adult", "empty_party_name"), ("Ada", "invalid_party_format")])
async def test_options_flow_rejects_bad_members(hass, setup, value, code):
    entry = await setup()
    result = await _options(hass, entry, value)
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"party_members": code}


async def test_plan_trip_party_builds_the_profile(hass, setup, call, hass_client):
    entry = await setup({"party_members": MEMBERS})
    res = await call("plan_trip", **PLAN, party=["ada", "Dov"], profile="alone")  # party wins; case ignored
    assert res["party"] == ["Ada", "Dov"]
    d = entry.runtime_data
    assert d.last_plan["party"] == ["Ada", "Dov"] and d.last_plan["profile"] == "custom"  # 1 adult + a seat child
    res = await call("plan_trip", **PLAN, party=["Ada", "Cleo", "Dov", "Ben"])
    assert d.last_plan["profile"] == "family"
    res = await call("plan_trip", **PLAN, party=["Ada", "Cleo", "Dov"])
    assert d.last_plan["profile"] == "adult_two_children"
    res = await call("plan_trip", **PLAN)
    assert res["party"] is None and d.last_plan["profile"] == "alone"  # profile still works without party

    client = await hass_client()
    body = await (await client.get("/api/hamburg_mobility/map")).json()
    assert body["party_members"] == [{"name": "Ada", "kind": "adult", "icon": "adult-tall"}, {"name": "Ben", "kind": "adult", "icon": "adult-tall"},
                                     {"name": "Cleo", "kind": "booster", "icon": "child"}, {"name": "Dov", "kind": "seat", "icon": "toddler"}]


async def test_plan_trip_party_errors(hass, setup, call):
    await setup({"party_members": MEMBERS})
    with pytest.raises(ServiceValidationError, match="Valid names: Ada, Ben, Cleo, Dov"):
        await call("plan_trip", **PLAN, party=["Ada", "Zed"])
    with pytest.raises(ServiceValidationError, match="without an adult"):
        await call("plan_trip", **PLAN, party=["Cleo"])


async def test_party_without_configured_members_and_empty_map_list(hass, setup, call, hass_client):
    await setup()
    with pytest.raises(ServiceValidationError, match="party_members"):
        await call("plan_trip", **PLAN, party=["Ada"])
    client = await hass_client()
    assert (await (await client.get("/api/hamburg_mobility/map")).json())["party_members"] == []
