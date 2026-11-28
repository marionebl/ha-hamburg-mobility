"""Next-departure sensor per configured stop."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import DeparturesCoordinator
from .data import HmConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: HmConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    sensors = [DepartureSensor(entry, c) for c in entry.runtime_data.departures]
    # Drop sensors of stops that were removed from the options.
    keep = {s.unique_id for s in sensors}
    registry = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.domain == "sensor" and ent.unique_id not in keep:
            registry.async_remove(ent.entity_id)
    async_add_entities(sensors)


class DepartureSensor(CoordinatorEntity[DeparturesCoordinator], SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:bus-clock"

    def __init__(self, entry: HmConfigEntry, coordinator: DeparturesCoordinator) -> None:
        super().__init__(coordinator)
        # Keyed by the configured text, so reordering the stops keeps the entity.
        self._attr_unique_id = f"{entry.entry_id}_stop_{coordinator.query.lower()}"
        self._attr_name = f"Departures {coordinator.query}"

    @property
    def native_value(self) -> datetime | None:
        deps = self.coordinator.data or []
        return deps[0].departure if deps else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stop = self.coordinator.stop or {}
        return {
            "stop_name": stop.get("name"),
            "departures": [
                {"line": d.line, "headsign": d.headsign, "planned": d.scheduled_departure.isoformat(),
                 "realtime": d.real_time}
                for d in (self.coordinator.data or [])[:5]
            ],
        }
