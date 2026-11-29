"""party_members icons: options flow validation and the map endpoint."""
from homeassistant.data_entry_flow import FlowResultType

MEMBERS = "Ada=adult, Ben=adult@adult-small, Cleo=booster@child, Dov=seat@toddler"


async def test_the_map_endpoint_returns_an_icon_per_member(hass, setup, hass_client):
    await setup({"party_members": MEMBERS})
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["party_members"] == [{"name": "Ada", "kind": "adult", "icon": "adult-tall"}, {"name": "Ben", "kind": "adult", "icon": "adult-small"},
                                     {"name": "Cleo", "kind": "booster", "icon": "child"}, {"name": "Dov", "kind": "seat", "icon": "toddler"}]


async def test_options_flow_accepts_icons_and_rejects_an_unknown_one(hass, setup):
    entry = await setup()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    bad = await hass.config_entries.options.async_configure(result["flow_id"], {"party_members": "Ada=adult@giant"})
    assert bad["type"] is FlowResultType.FORM and bad["errors"] == {"party_members": "invalid_party_icon"}
    good = await hass.config_entries.options.async_configure(bad["flow_id"], {"party_members": MEMBERS})
    assert good["type"] is FlowResultType.CREATE_ENTRY and good["data"]["party_members"] == MEMBERS
