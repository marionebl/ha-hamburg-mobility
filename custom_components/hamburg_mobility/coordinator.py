"""Data coordinators: one per source so a failing source cannot break the others."""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .core import TransitousClient
from .core.models import Departure

_LOGGER = logging.getLogger(__name__)


class SourceCoordinator(DataUpdateCoordinator[Any]):
    """Never raises: keeps the last good data and records the error in `error`."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, name: str, interval: timedelta,
                 fetch: Callable[[], Awaitable[Any]], empty: Any,
                 retry: timedelta | None = None) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"hamburg_mobility {name}",
                         update_interval=interval)
        self.source = name
        self.error: str | None = None
        self._interval, self._retry, self._fetch, self._empty = interval, retry, fetch, empty
        self._has_data = False

    async def _async_update_data(self) -> Any:
        try:
            data = await self._fetch()
        except Exception as err:  # noqa: BLE001 - isolate every source failure
            self.error = f"{type(err).__name__}: {err}"
            _LOGGER.warning("%s update failed: %s", self.source, self.error)
            self.update_interval = self._retry if (self._retry and not self._has_data) else self._interval
            return self.data if self._has_data else self._empty
        self.error, self._has_data, self.update_interval = None, True, self._interval
        return data


class DeparturesCoordinator(DataUpdateCoordinator[list[Departure]]):
    """Next departures of one stop. The stop name is resolved once."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: TransitousClient,
                 query: str, resolve: Callable[[TransitousClient, str], Awaitable[dict[str, Any]]],
                 interval: timedelta) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"hamburg_mobility stop {query}",
                         update_interval=interval)
        self.query, self.stop = query, None
        self._client, self._resolve = client, resolve

    async def _async_update_data(self) -> list[Departure]:
        try:
            if self.stop is None:
                self.stop = await self._resolve(self._client, self.query)
            return await self._client.stoptimes(self.stop["id"], 5)
        except Exception as err:  # noqa: BLE001 - surfaces as unavailable sensor
            raise UpdateFailed(f"{self.query}: {err}") from err
