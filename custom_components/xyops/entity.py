"""Base entities, and entities that come and go with xyOps events and servers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import XyOpsConfigEntry, XyOpsCoordinator, XyOpsData


class XyOpsEntity(CoordinatorEntity[XyOpsCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: XyOpsCoordinator, unique_suffix: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{unique_suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="xyOps",
            manufacturer="PixlCore",
            model="Job scheduler",
            sw_version=coordinator.data.version if coordinator.data else None,
            configuration_url=coordinator.client.base_url,
        )

    @property
    def data(self) -> XyOpsData:
        return self.coordinator.data


class XyOpsEventEntity(XyOpsEntity):
    """Entity of one xyOps event; its name follows the event's title."""

    def __init__(self, coordinator: XyOpsCoordinator, event_id: str, kind: str) -> None:
        super().__init__(coordinator, f"event_{event_id}_{kind}")
        self.event_id = event_id

    @property
    def event(self) -> dict[str, Any]:
        return self.data.events.get(self.event_id) or {}

    @property
    def translation_placeholders(self) -> Mapping[str, str]:
        return {"event": " ".join((self.event.get("title") or self.event_id).split())}

    @property
    def available(self) -> bool:
        return super().available and bool(self.event)


class XyOpsServerEntity(XyOpsEntity):
    """Entity of one server running xySat; its name follows the hostname."""

    def __init__(self, coordinator: XyOpsCoordinator, server_id: str, kind: str) -> None:
        super().__init__(coordinator, f"server_{server_id}_{kind}")
        self.server_id = server_id

    @property
    def server(self) -> dict[str, Any]:
        return self.data.servers.get(self.server_id) or {}

    @property
    def translation_placeholders(self) -> Mapping[str, str]:
        return {"server": self.server.get("title") or self.server.get("hostname") or self.server_id}

    @property
    def available(self) -> bool:
        return super().available and bool(self.server)


def track_items(
    entry: XyOpsConfigEntry,
    add: Callable[[Iterable[Entity]], None],
    current: Callable[[XyOpsData], Iterable[str]],
    factory: Callable[[str], Iterable[Entity]],
    platform: str,
) -> None:
    """Create entities for every event (or server) now and for those added later; remove those deleted."""
    coordinator = entry.runtime_data
    known: dict[str, list[str]] = {}

    @callback
    def sync() -> None:
        if not coordinator.data:
            return
        ids = set(current(coordinator.data))
        new: list[Entity] = []
        for item_id in ids - set(known):
            entities = list(factory(item_id))
            known[item_id] = [e.unique_id for e in entities if e.unique_id]
            new.extend(entities)
        if new:
            add(new)
        registry = er.async_get(coordinator.hass)
        for item_id in set(known) - ids:
            for uid in known.pop(item_id):
                if entity_id := registry.async_get_entity_id(platform, DOMAIN, uid):
                    registry.async_remove(entity_id)

    sync()
    entry.async_on_unload(coordinator.async_add_listener(sync))
