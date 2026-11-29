"""party_rules option: options flow validation, map endpoint (invented names and zones)."""
from homeassistant.data_entry_flow import FlowResultType

MEMBERS = "Ada=adult, Ben=adult@adult-small, Cleo=booster@child, Dov=seat@toddler"
RULES = "zone.school=Cleo, type:swimming_pool=cleo+Dov"


async def test_the_map_endpoint_returns_the_parsed_rules(hass, setup, hass_client):
    await setup({"party_members": MEMBERS, "party_rules": RULES})
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["party_rules"] == [{"key": "zone.school", "members": ["Cleo"]}, {"key": "type:swimming_pool", "members": ["Cleo", "Dov"]}]


async def test_no_rules_or_unusable_ones_give_an_empty_list(hass, setup, hass_client):
    await setup({"party_members": MEMBERS})
    assert (await (await (await hass_client()).get("/api/hamburg_mobility/map")).json())["party_rules"] == []


async def test_options_flow_validates_rules_against_the_members(hass, setup):
    entry = await setup()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    for raw, code in (("zone.school=Eve", "unknown_rule_member"), ("school=Cleo", "invalid_rule_key"), ("zone.school", "invalid_rule_format")):
        bad = await hass.config_entries.options.async_configure(result["flow_id"], {"party_members": MEMBERS, "party_rules": raw})
        assert bad["type"] is FlowResultType.FORM and bad["errors"] == {"party_rules": code}
        result = bad
    good = await hass.config_entries.options.async_configure(result["flow_id"], {"party_members": MEMBERS, "party_rules": RULES})
    assert good["type"] is FlowResultType.CREATE_ENTRY and good["data"]["party_rules"] == RULES


async def test_rules_without_members_are_refused_and_clearing_removes_them(hass, setup):
    entry = await setup({"party_members": MEMBERS, "party_rules": RULES})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    bad = await hass.config_entries.options.async_configure(result["flow_id"], {"party_rules": RULES})
    assert bad["errors"] == {"party_rules": "unknown_rule_member"}
    good = await hass.config_entries.options.async_configure(bad["flow_id"], {"party_members": MEMBERS})
    assert good["data"]["party_rules"] == ""
