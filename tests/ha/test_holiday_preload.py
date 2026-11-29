"""The holiday calendar loads off the event loop during setup (HA flags the import as blocking)."""
from datetime import date


async def test_setup_preloads_this_and_next_years_holidays(hass, setup):
    from custom_components.hamburg_mobility.core import rules
    rules._hh_holidays.cache_clear()
    await setup()
    years = {date.today().year, date.today().year + 1}
    assert rules._hh_holidays.cache_info().currsize >= len(years)
