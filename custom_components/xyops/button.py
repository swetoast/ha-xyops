"""One "run now" button per event (run_jobs privilege)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import XyOpsConfigEntry, XyOpsCoordinator
from .entity import XyOpsEventEntity, track_items
from .services import refused

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: XyOpsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    track_items(
        entry,
        async_add_entities,
        lambda d: d.events,
        lambda eid: (RunEventButton(c, eid),),
        "button",
    )


class RunEventButton(XyOpsEventEntity, ButtonEntity):
    _attr_translation_key = "run_event"
    _attr_entity_registry_enabled_default = False

    def __init__(self, c: XyOpsCoordinator, event_id: str) -> None:
        super().__init__(c, event_id, "run")

    async def async_press(self) -> None:
        async with refused():
            await self.coordinator.client.run_event(self.event_id)
        await self.coordinator.async_request_refresh()
