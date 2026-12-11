"""xyOps sensors: overview sensors plus one status sensor per event (details in attributes)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import is_success
from .coordinator import XyOpsConfigEntry, XyOpsCoordinator
from .entity import XyOpsEntity, XyOpsEventEntity, track_items
from .timing import is_scheduled, next_run

PARALLEL_UPDATES = 0

EVENT_STATES = ["ok", "failed", "running", "never_run"]


def iso(epoch: float) -> str | None:
    return datetime.fromtimestamp(epoch, tz=UTC).isoformat() if epoch > 0 else None


def finished_attrs(j: dict[str, Any]) -> dict[str, Any]:
    """A finished run, as listed in Recent jobs (same keys as the Cronicle integration)."""
    return {
        "id": j["id"],
        "event": j["event"],
        "title": j["title"],
        "exit_code": j["code"],
        "success": is_success(j["code"]),
        "elapsed_s": round(j["elapsed"]),
        "hostname": j["hostname"],
        "category": j["category"],
        "plugin": j["plugin"],
        "source": j["source"],
        "description": j["description"],
        "time_start": j["started"],
        "time_end": j["completed"],
        "finished": iso(j["completed"]),
    }


def active_attrs(j: dict[str, Any]) -> dict[str, Any]:
    """A running job, as listed in Active jobs."""
    return {
        "id": j["id"],
        "event": j["event"],
        "title": j["title"],
        "source": j["source"],
        "state": j["state"],
        "elapsed_s": round(dt_util.utcnow().timestamp() - j["started"]) if j["started"] else 0,
        "progress_pct": round(j["progress"] * 100, 1),
        "hostname": j["hostname"],
        "category": j["category"],
        "plugin": j["plugin"],
        "cpu_pct": round(j["cpu"], 1),
        "memory_mb": round(j["mem"] / 1024 / 1024, 1),
    }


async def async_setup_entry(
    hass: HomeAssistant, entry: XyOpsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities(
        [ActiveJobsSensor(c), RecentJobsSensor(c), LastJobSensor(c), FailingEventsSensor(c)]
    )
    track_items(
        entry, async_add_entities, lambda d: d.events, lambda eid: (EventSensor(c, eid),), "sensor"
    )


class ActiveJobsSensor(XyOpsEntity, SensorEntity):
    _attr_translation_key = "active_jobs"
    _attr_native_unit_of_measurement = "jobs"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "active_jobs")

    @property
    def native_value(self) -> int:
        return len(self.data.active_jobs)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"jobs": [active_attrs(j) for j in self.data.active_jobs]}


class RecentJobsSensor(XyOpsEntity, SensorEntity):
    _attr_translation_key = "recent_jobs"
    _attr_native_unit_of_measurement = "jobs"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "recent_jobs")

    @property
    def _jobs(self) -> list[dict[str, Any]]:
        return self.data.recent_jobs[: self.coordinator.recent_count]

    @property
    def native_value(self) -> int:
        return len(self._jobs)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "jobs": [finished_attrs(j) for j in self._jobs],
            "history_total": self.data.history_total,
        }


class LastJobSensor(XyOpsEntity, SensorEntity):
    """The newest finished run; its result, duration and finish time are attributes."""

    _attr_translation_key = "last_job"

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "last_job")

    @property
    def _last(self) -> dict[str, Any] | None:
        return self.data.recent_jobs[0] if self.data.recent_jobs else None

    @property
    def native_value(self) -> str | None:
        return self._last["title"] if self._last else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not (j := self._last):
            return {}
        a = finished_attrs(j)
        return {"job_id": a.pop("id"), **{k: v for k, v in a.items() if k != "title"}}


class FailingEventsSensor(XyOpsEntity, SensorEntity):
    """How many events failed on their last run; event counts as attributes."""

    _attr_translation_key = "failing_events"
    _attr_native_unit_of_measurement = "events"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, c: XyOpsCoordinator) -> None:
        super().__init__(c, "failing_events")

    @property
    def _failing(self) -> list[str]:
        d = self.data
        return sorted(
            " ".join(d.events[i].get("title", i).split()) for i in d.events if d.event_failed(i)
        )

    @property
    def native_value(self) -> int:
        return len(self._failing)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.data
        return {
            "events": self._failing,
            "total_events": len(d.events),
            "enabled_events": sum(1 for e in d.events.values() if e.get("enabled")),
        }


class EventSensor(XyOpsEventEntity, SensorEntity):
    """One sensor per event: OK, failed, running or never run, with the last and next run as attributes."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = EVENT_STATES
    _attr_translation_key = "event"

    def __init__(self, c: XyOpsCoordinator, event_id: str) -> None:
        super().__init__(c, event_id, "status")

    @property
    def native_value(self) -> str:
        if self.data.event_running(self.event_id):
            return "running"
        failed = self.data.event_failed(self.event_id)
        return "never_run" if failed is None else "failed" if failed else "ok"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d, ev = self.data, self.event
        run = d.last_runs.get(self.event_id) or {}
        triggers = ev.get("triggers")
        nxt = (
            next_run(triggers, dt_util.now(), dt_util.get_default_time_zone())
            if d.scheduler_enabled and ev.get("enabled")
            else None
        )
        return {
            "enabled": bool(ev.get("enabled")),
            "workflow": ev.get("type") == "workflow",
            "last_run": iso(run["completed"]) if run else None,
            "next_run": nxt.isoformat() if nxt else None,
            "exit_code": run.get("code"),
            "duration_s": round(run["elapsed"], 1) if run else None,
            "description": run.get("description") or None,
            "on_demand": not is_scheduled(triggers),
            "schedule": [
                t for t in triggers or [] if t.get("type") in ("schedule", "interval", "single")
            ]
            or None,
            "event_id": self.event_id,
        }
