"""Automation triggers: a job finished, failed or succeeded."""

from __future__ import annotations

from typing import Any, override

from homeassistant.const import ATTR_CONFIG_ENTRY_ID, ATTR_ENTITY_ID, CONF_OPTIONS
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.trigger import (
    Trigger,
    TriggerActionRunner,
    TriggerConfig,
    TriggerNotTriggeredReporter,
)
from homeassistant.helpers.typing import ConfigType
import probatio

from .api import is_success
from .const import DOMAIN, SIGNAL_JOB_FINISHED

_CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_OPTIONS, default=dict): {
            probatio.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
            probatio.Optional(
                ATTR_ENTITY_ID
            ): cv.entity_ids,  # event status sensors of this integration
        },
    }
)


class _JobTrigger(Trigger):
    """Fires once per finished run of an event (a workflow counts once, not per step)."""

    _wants: bool | None = None  # True: only successes, False: only failures, None: both

    @classmethod
    @override
    async def async_validate_config(cls, hass: HomeAssistant, config: ConfigType) -> ConfigType:
        return _CONFIG_SCHEMA(config)

    def __init__(self, hass: HomeAssistant, config: TriggerConfig) -> None:
        super().__init__(hass, config)
        options = config.options or {}
        self._entry_id: str | None = options.get(ATTR_CONFIG_ENTRY_ID)
        self._entity_ids: list[str] = options.get(ATTR_ENTITY_ID) or []

    def _event_ids(self) -> set[str] | None:
        """Event IDs behind the chosen sensors, looked up when a job finishes so renames are no problem."""
        if not self._entity_ids:
            return None
        registry = er.async_get(self._hass)
        ids: set[str] = set()
        for entity_id in self._entity_ids:
            entry = registry.async_get(entity_id)
            if entry and entry.platform == DOMAIN and "_event_" in entry.unique_id:
                ids.add(entry.unique_id.split("_event_", 1)[1].removesuffix("_status"))
        return ids

    @override
    async def async_attach_runner(
        self,
        run_action: TriggerActionRunner,
        did_not_trigger: TriggerNotTriggeredReporter | None = None,
    ) -> CALLBACK_TYPE:

        @callback
        def finished(entry_id: str, job: dict[str, Any]) -> None:
            if self._entry_id and entry_id != self._entry_id:
                return
            wanted = self._event_ids()
            if wanted is not None and job["event"] not in wanted:
                return
            success = is_success(job["code"])
            if self._wants is not None and success != self._wants:
                return
            run_action(
                {
                    "config_entry_id": entry_id,
                    "job_id": job["id"],
                    "event_id": job["event"],
                    "event": job["title"],
                    "success": success,
                    "code": job["code"],
                    "description": job["description"],
                    "elapsed": round(job["elapsed"], 1),
                    "hostname": job["hostname"],
                    "source": job["source"],
                },
                f"{job['title']} {'succeeded' if success else 'failed'}",
            )

        return async_dispatcher_connect(self._hass, SIGNAL_JOB_FINISHED, finished)


class JobFinishedTrigger(_JobTrigger):
    _wants = None


class JobSucceededTrigger(_JobTrigger):
    _wants = True


class JobFailedTrigger(_JobTrigger):
    _wants = False


TRIGGERS: dict[str, type[Trigger]] = {
    "job_finished": JobFinishedTrigger,
    "job_succeeded": JobSucceededTrigger,
    "job_failed": JobFailedTrigger,
}


async def async_get_triggers(hass: HomeAssistant) -> dict[str, type[Trigger]]:
    """Return the triggers of the xyOps integration."""
    return TRIGGERS
