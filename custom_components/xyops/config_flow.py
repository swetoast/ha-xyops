"""xyOps config flow: setup, reauthentication, reconfiguration and options."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import probatio

from .api import XyOpsAuthError, XyOpsClient, XyOpsConnectionError, XyOpsError
from .const import (
    CONF_API_KEY,
    CONF_HOST,
    CONF_POLL_INTERVAL,
    CONF_PORT,
    CONF_RECENT_JOBS_COUNT,
    CONF_USE_SSL,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_RECENT_JOBS_COUNT,
    DOMAIN,
    MAX_RECENT_JOBS_COUNT,
)
from .coordinator import XyOpsConfigEntry

_KEY = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))


def _number(low: int, high: int, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


CONNECTION_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): selector.TextSelector(),
        probatio.Required(CONF_PORT, default=DEFAULT_PORT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=65535, step=1, mode=selector.NumberSelectorMode.BOX
            )
        ),
        probatio.Required(CONF_API_KEY): _KEY,
        probatio.Required(CONF_USE_SSL, default=False): selector.BooleanSelector(),
    }
)


def _clean(user_input: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **user_input,
        CONF_HOST: str(user_input[CONF_HOST]).strip(),
        CONF_PORT: int(user_input[CONF_PORT]),
    }


async def _validate(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """Return an error key, or None when xyOps answers with this key."""
    client = XyOpsClient(
        data[CONF_HOST],
        data[CONF_PORT],
        data[CONF_API_KEY],
        async_get_clientsession(hass),
        data.get(CONF_USE_SSL, False),
    )
    try:
        await client.global_state()
    except XyOpsAuthError:
        return "invalid_auth"
    except XyOpsConnectionError:
        return "cannot_connect"
    except XyOpsError:
        return "unknown"
    return None


class XyOpsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: XyOpsConfigEntry) -> XyOpsOptionsFlow:
        return XyOpsOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _clean(user_input)
            await self.async_set_unique_id(f"{data[CONF_HOST]}:{data[CONF_PORT]}")
            self._abort_if_unique_id_configured()
            if not (error := await _validate(self.hass, data)):
                return self.async_create_entry(title=f"xyOps ({data[CONF_HOST]})", data=data)
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=self.add_suggested_values_to_schema(CONNECTION_SCHEMA, user_input),
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (
                error := await _validate(
                    self.hass, {**entry.data, CONF_API_KEY: user_input[CONF_API_KEY]}
                )
            ):
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            data_schema=probatio.Schema({probatio.Required(CONF_API_KEY): _KEY}),
            description_placeholders={"host": entry.data[CONF_HOST]},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **_clean(user_input)}
            if not (error := await _validate(self.hass, data)):
                return self.async_update_reload_and_abort(
                    entry,
                    data=data,
                    title=f"xyOps ({data[CONF_HOST]})",
                    unique_id=f"{data[CONF_HOST]}:{data[CONF_PORT]}",
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reconfigure",
            errors=errors,
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, user_input or dict(entry.data)
            ),
        )


class XyOpsOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={k: int(v) for k, v in user_input.items()})
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_POLL_INTERVAL,
                        default=options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
                    ): _number(10, 3600, "s"),
                    probatio.Required(
                        CONF_RECENT_JOBS_COUNT,
                        default=options.get(CONF_RECENT_JOBS_COUNT, DEFAULT_RECENT_JOBS_COUNT),
                    ): _number(1, MAX_RECENT_JOBS_COUNT, "jobs"),
                }
            ),
        )
