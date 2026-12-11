"""Scheduler switch (update_state privilege) and one enable switch per event (edit_events)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import XyOpsConfigEntry, XyOpsCoordinator
from .entity import XyOpsEntity, XyOpsEventEntity, track_items
from .services import refused

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: XyOpsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([SchedulerSwitch(c)])
    track_items(
        entry, async_add_entities, lambda d: d.events, lambda eid: (EventSwitch(c, eid),), "switch"
    )


class SchedulerSwitch(XyOpsEntity, SwitchEntity):
    """Pauses or resumes every scheduled event in xyOps."""

    _attr_translation_key = "scheduler"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "scheduler_switch")

    @property
    def is_on(self) -> bool:
        return self.data.scheduler_enabled

    async def _set(self, on: bool) -> None:
        async with refused():
            await self.coordinator.client.set_scheduler_enabled(on)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class EventSwitch(XyOpsEventEntity, SwitchEntity):
    """Event enabled in xyOps."""

    _attr_translation_key = "event_enabled"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, c: XyOpsCoordinator, event_id: str) -> None:
        super().__init__(c, event_id, "enabled")

    @property
    def is_on(self) -> bool:
        return bool(self.event.get("enabled"))

    async def _set(self, on: bool) -> None:
        async with refused():
            await self.coordinator.client.set_event_enabled(self.event_id, on)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
