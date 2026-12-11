"""Diagnostics. The API key, host, server addresses and job descriptions are redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_HOST
from .coordinator import XyOpsConfigEntry

TO_REDACT = {
    CONF_API_KEY,
    CONF_HOST,
    "ip",
    "keywords",
    "params",
    "notes",
    "username",
    "description",
    "actions",
    "secrets",
    "hostname",
    "title",
    "unique_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: XyOpsConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = asdict(coordinator.data) if coordinator.data else {}
    data["online"] = sorted(data.get("online", []))
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "data": async_redact_data(data, TO_REDACT),
    }
