"""xyOps binary sensors: scheduler, last job failed, and one connection sensor per server."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import is_success
from .coordinator import XyOpsConfigEntry, XyOpsCoordinator
from .entity import XyOpsEntity, XyOpsServerEntity, track_items

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: XyOpsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([SchedulerSensor(c), LastJobFailedSensor(c)])
    track_items(
        entry,
        async_add_entities,
        lambda d: d.servers,
        lambda sid: (ServerConnectedSensor(c, sid),),
        "binary_sensor",
    )


class SchedulerSensor(XyOpsEntity, BinarySensorEntity):
    _attr_translation_key = "scheduler"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "scheduler_enabled")

    @property
    def is_on(self) -> bool:
        return self.data.scheduler_enabled


class LastJobFailedSensor(XyOpsEntity, BinarySensorEntity):
    _attr_translation_key = "last_job_failed"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "last_job_failed")

    @property
    def _last(self) -> dict[str, Any] | None:
        return self.data.recent_jobs[0] if self.data.recent_jobs else None

    @property
    def is_on(self) -> bool | None:
        return not is_success(self._last["code"]) if self._last else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not (j := self._last):
            return {}
        return {
            "job_title": j["title"],
            "exit_code": j["code"],
            "description": j["description"],
            "hostname": j["hostname"],
        }


class ServerConnectedSensor(XyOpsServerEntity, BinarySensorEntity):
    """Whether the server's xySat agent is connected to xyOps (it can only run jobs while it is)."""

    _attr_translation_key = "server_connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, c: XyOpsCoordinator, server_id: str) -> None:
        super().__init__(c, server_id, "connected")

    @property
    def is_on(self) -> bool:
        return self.server_id in self.data.online

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self.server
        info = s.get("info") or {}
        os_info = info.get("os") or {}
        return {
            "hostname": s.get("hostname"),
            "ip": str(s.get("ip") or "").removeprefix("::ffff:") or None,
            "os": " ".join(
                str(os_info[k])
                for k in ("distro", "release")
                if os_info.get(k) and str(os_info[k]).lower() != "unknown"
            )
            or None,
            "satellite_version": info.get("satellite"),
            "enabled": bool(s.get("enabled")),
            "server_id": self.server_id,
        }
