"""Actions: run an event, abort a running job."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
import probatio

from .api import XyOpsConnectionError, XyOpsError
from .const import DOMAIN
from .coordinator import XyOpsConfigEntry

ATTR_EVENT = "event"
ATTR_JOB_ID = "job_id"

RUN_EVENT_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string, probatio.Required(ATTR_EVENT): cv.string}
)
ABORT_JOB_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string, probatio.Required(ATTR_JOB_ID): cv.string}
)


@asynccontextmanager
async def refused() -> AsyncIterator[None]:
    """Turn a failed xyOps call into an error the user sees."""
    try:
        yield
    except XyOpsConnectionError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="unreachable",
            translation_placeholders={"error": str(err)},
        ) from err
    except XyOpsError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="call_failed",
            translation_placeholders={"error": str(err)},
        ) from err


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions of the xyOps integration."""

    async def run_event(call: ServiceCall) -> ServiceResponse:
        entry: XyOpsConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        coordinator = entry.runtime_data
        wanted = call.data[ATTR_EVENT]
        events = coordinator.data.events
        event_id = (
            wanted
            if wanted in events
            else next(
                (i for i, e in events.items() if _norm(e.get("title") or "") == _norm(wanted)), None
            )
        )
        if event_id is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_event",
                translation_placeholders={"event": wanted},
            )
        async with refused():
            job_id = await coordinator.client.run_event(event_id)
        await coordinator.async_request_refresh()
        return {"job_id": job_id, "event_id": event_id} if call.return_response else None

    async def abort_job(call: ServiceCall) -> None:
        entry: XyOpsConfigEntry = service.async_get_config_entry(
            hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
        )
        async with refused():
            await entry.runtime_data.client.abort_job(call.data[ATTR_JOB_ID])
        await entry.runtime_data.async_request_refresh()

    hass.services.async_register(
        DOMAIN,
        "run_event",
        run_event,
        schema=RUN_EVENT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, "abort_job", abort_job, schema=ABORT_JOB_SCHEMA)
