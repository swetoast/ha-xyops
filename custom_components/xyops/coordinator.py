"""xyOps coordinator: scheduler state, events, servers, running and finished jobs."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from time import monotonic
from typing import Any, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .api import XyOpsAuthError, XyOpsClient, XyOpsConnectionError, XyOpsError, is_success, to_float
from .const import (
    CONF_POLL_INTERVAL,
    CONF_RECENT_JOBS_COUNT,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_RECENT_JOBS_COUNT,
    DOMAIN,
    HISTORY_SCAN,
    SIGNAL_JOB_FINISHED,
    SLOW_REFRESH_MIN,
)

_LOGGER = logging.getLogger(__name__)

type XyOpsConfigEntry = ConfigEntry[XyOpsCoordinator]


@dataclass
class XyOpsData:
    scheduler_enabled: bool = False
    version: str | None = None
    events: dict[str, dict[str, Any]] = field(default_factory=dict)  # by event ID
    servers: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # every known server, by server ID
    online: set[str] = field(default_factory=set)  # IDs of connected servers
    active_jobs: list[dict[str, Any]] = field(
        default_factory=list
    )  # normalized, see XyOpsCoordinator.job
    recent_jobs: list[dict[str, Any]] = field(default_factory=list)  # normalized runs, newest first
    history_total: int = 0
    last_runs: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # newest finished run per event

    def event_running(self, event_id: str) -> bool:
        return any(j["event"] == event_id for j in self.active_jobs)

    def event_failed(self, event_id: str) -> bool | None:
        run = self.last_runs.get(event_id)
        return None if run is None else not is_success(run["code"])


def event_of(job: dict[str, Any]) -> str:
    """Event ID of a job; workflow steps carry it in workflow.event."""
    return job.get("event") or (job.get("workflow") or {}).get("event") or ""


class XyOpsCoordinator(DataUpdateCoordinator[XyOpsData]):
    config_entry: XyOpsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: XyOpsConfigEntry, client: XyOpsClient) -> None:
        interval = int(entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self.recent_count = int(
            entry.options.get(CONF_RECENT_JOBS_COUNT, DEFAULT_RECENT_JOBS_COUNT)
        )
        self._servers: dict[str, dict[str, Any]] = {}
        self._categories: dict[str, str] = {}
        self._plugins: dict[str, str] = {}
        self._events: dict[str, dict[str, Any]] = {}
        self._last_runs: dict[str, dict[str, Any]] = {}  # raw jobs
        self._slow_at = 0.0
        self._seen_jobs: set[str] | None = None

    @override
    async def _async_update_data(self) -> XyOpsData:
        c = self.client
        try:
            state, events, active, (finished, total), (connected, masters) = await asyncio.gather(
                c.global_state(),
                c.events(),
                c.active_jobs(),
                c.finished_jobs(HISTORY_SCAN),
                c.connected(),
            )
            events_by_id = {e["id"]: e for e in events if isinstance(e, dict) and e.get("id")}
            await self._slow_refresh(events_by_id, connected)
        except XyOpsAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except XyOpsConnectionError as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        except XyOpsError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        renamed = any(
            eid in self._events and self._events[eid].get("title") != e.get("title")
            for eid, e in events_by_id.items()
        )
        if renamed:  # entity names are cached, so a reload is the clean way to rename them
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        self._events = events_by_id
        for job in reversed(finished):  # oldest first, so the newest wins
            if job.get("event") and job.get("type") != "adhoc":
                self._last_runs[job["event"]] = job
        self._announce_finished(finished)
        return XyOpsData(
            scheduler_enabled=bool((state.get("scheduler") or {}).get("enabled")),
            version=next((m.get("version") for m in masters.values() if m.get("master")), None),
            events=events_by_id,
            servers=dict(self._servers),
            online=set(connected),
            active_jobs=[self.job(j) for j in active],
            # A workflow's own job only steers its steps; the steps are the runs on the servers.
            recent_jobs=[self.job(j) for j in finished if j.get("type") != "workflow"],
            history_total=total,
            last_runs={k: self.job(v) for k, v in self._last_runs.items() if k in events_by_id},
        )

    async def _slow_refresh(
        self, events: dict[str, dict[str, Any]], connected: dict[str, dict[str, Any]]
    ) -> None:
        """Servers, category and plugin names, and the last run of events not in the recent rows."""
        unknown_server = any(sid not in self._servers for sid in connected)
        if (
            self._slow_at
            and monotonic() - self._slow_at < SLOW_REFRESH_MIN * 60
            and not unknown_server
        ):
            return
        servers, categories, plugins = await asyncio.gather(
            self.client.known_servers(), self.client.categories(), self.client.plugins()
        )
        self._servers = {s["id"]: s for s in servers if s.get("id")}
        self._categories = {c["id"]: c.get("title") or c["id"] for c in categories if c.get("id")}
        self._plugins = {p["id"]: p.get("title") or p["id"] for p in plugins if p.get("id")}
        missing = [eid for eid in events if eid not in self._last_runs]
        results = await asyncio.gather(
            *(self.client.finished_jobs(1, f"event:{eid}") for eid in missing),
            return_exceptions=True,
        )
        for eid, result in zip(missing, results, strict=True):
            if isinstance(result, tuple) and result[0]:
                self._last_runs[eid] = result[0][0]
        self._slow_at = monotonic()

    def job(self, j: dict[str, Any]) -> dict[str, Any]:
        """One job in the layout the attributes, triggers and services use."""
        event_id = event_of(j)
        server = self._servers.get(j.get("server") or "") or {}
        cpu, mem = j.get("cpu") or {}, j.get("mem") or {}
        return {
            "id": j.get("id", ""),
            "event": event_id,
            "title": " ".join(
                (
                    (self._events.get(event_id) or {}).get("title")
                    or j.get("label")
                    or event_id
                    or "Unknown"
                ).split()
            ),
            "code": j.get("code", 0) if j.get("completed") else None,  # None while running
            "description": j.get("description") or "",
            "hostname": server.get("hostname") or "",
            "server": j.get("server") or "",
            "category": self._categories.get(j.get("category") or "", j.get("category") or ""),
            "plugin": self._plugins.get(j.get("plugin") or "", j.get("plugin") or ""),
            "source": j.get("source") or "",
            "workflow_job": (j.get("workflow") or {}).get("job") or "",
            "state": j.get("state") or "",
            "progress": to_float(j.get("progress")),
            "started": to_float(j.get("started")),
            "completed": to_float(j.get("completed")),
            "elapsed": to_float(j.get("elapsed")),
            "cpu": to_float(cpu.get("current")),
            "mem": to_float(mem.get("current")),
        }

    def _announce_finished(self, finished: list[dict[str, Any]]) -> None:
        """Tell the triggers about runs that finished since the last poll (not about older ones at startup).

        One message per event run: a plain job, or a workflow (its overall result), not its steps.
        """
        ids = [j["id"] for j in finished if j.get("id")]
        if self._seen_jobs is None:
            self._seen_jobs = set(ids)
            return
        for raw in reversed(finished):
            if (
                raw.get("id") in self._seen_jobs
                or raw.get("type") == "adhoc"
                or not raw.get("event")
            ):
                continue
            job = self.job(raw)
            if raw.get("type") == "workflow":  # name the servers its steps ran on
                job["hostname"] = ", ".join(
                    sorted(
                        {
                            self.job(s)["hostname"]
                            for s in finished
                            if (s.get("workflow") or {}).get("job") == raw["id"]
                        }
                        - {""}
                    )
                )
            async_dispatcher_send(self.hass, SIGNAL_JOB_FINISHED, self.config_entry.entry_id, job)
        self._seen_jobs = set(ids) | set(list(self._seen_jobs)[-500:])
