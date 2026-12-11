"""xyOps REST API client (https://github.com/pixlcore/xyops/blob/main/docs/api.md)."""

from __future__ import annotations

from typing import Any

import aiohttp

from .const import JOB_FIELDS


class XyOpsError(Exception):
    """A call failed or xyOps answered with a non-zero code."""


class XyOpsConnectionError(XyOpsError):
    """xyOps could not be reached."""


class XyOpsAuthError(XyOpsError):
    """The API key was rejected."""


class XyOpsClient:
    """Async wrapper for the xyOps REST API."""

    def __init__(
        self,
        host: str,
        port: int,
        api_key: str,
        session: aiohttp.ClientSession,
        use_ssl: bool = False,
    ) -> None:
        self.base_url = f"{'https' if use_ssl else 'http'}://{host}:{int(port)}"
        self._headers = {"X-API-Key": api_key}
        self._session = session

    async def _call(
        self,
        endpoint: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """GET with query parameters for reads, POST with a JSON body for changes."""
        url = f"{self.base_url}/api/app/{endpoint}/v1"
        try:
            async with self._session.request(
                "POST" if body is not None else "GET",
                url,
                headers=self._headers,
                json=body,
                params={k: str(v) for k, v in (query or {}).items()},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status in (401, 403):
                    raise XyOpsAuthError(f"{endpoint}: HTTP {resp.status}")
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except aiohttp.ClientResponseError as err:
            raise XyOpsError(f"{endpoint}: HTTP {err.status}") from err
        except aiohttp.ClientError as err:
            raise XyOpsConnectionError(f"{endpoint}: {err}") from err
        except TimeoutError as err:
            raise XyOpsConnectionError(f"{endpoint}: timed out") from err
        if not isinstance(data, dict):
            raise XyOpsError(f"{endpoint}: unexpected response")
        if data.get("code") not in (0, "0"):
            message = f"{endpoint}: {data.get('description') or data.get('code')}"
            if data.get("code") == "session":  # missing or invalid API key
                raise XyOpsAuthError(message)
            raise XyOpsError(message)
        return data

    # read (any valid API key)
    async def global_state(self) -> dict[str, Any]:
        return (await self._call("get_global_state")).get("state") or {}

    async def events(self) -> list[dict[str, Any]]:
        return (await self._call("get_events")).get("rows") or []

    async def active_jobs(self) -> list[dict[str, Any]]:
        return (await self._call("get_active_jobs")).get("rows") or []

    async def finished_jobs(self, limit: int, query: str = "*") -> tuple[list[dict[str, Any]], int]:
        """Newest first (job IDs are time-based, so the default sort is by start time)."""
        data = await self._call(
            "search_jobs",
            query={"query": query, "offset": 0, "limit": limit, "select": ",".join(JOB_FIELDS)},
        )
        return data.get("rows") or [], int((data.get("list") or {}).get("length") or 0)

    async def connected(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        """Connected worker servers and the conductor(s)."""
        data = await self._call("get_servers")
        return data.get("servers") or {}, data.get("masters") or {}

    async def known_servers(self) -> list[dict[str, Any]]:
        """Every server xyOps has seen, connected or not."""
        return (
            await self._call("search_servers", query={"query": "*", "offset": 0, "limit": 500})
        ).get("rows") or []

    async def categories(self) -> list[dict[str, Any]]:
        return (await self._call("get_categories")).get("rows") or []

    async def plugins(self) -> list[dict[str, Any]]:
        return (await self._call("get_plugins")).get("rows") or []

    # changes (each needs the matching API key privilege)
    async def run_event(self, event_id: str) -> str | None:
        """Privilege run_jobs. Returns the new job ID."""
        return (await self._call("run_event", body={"id": event_id})).get("id")

    async def abort_job(self, job_id: str) -> None:
        """Privilege abort_jobs."""
        await self._call("abort_job", body={"id": job_id})

    async def set_event_enabled(self, event_id: str, enabled: bool) -> None:
        """Privilege edit_events (update_event only changes the fields sent)."""
        await self._call("update_event", body={"id": event_id, "enabled": enabled})

    async def set_scheduler_enabled(self, enabled: bool) -> None:
        """Privilege update_state (the API docs say admin only, xyOps accepts update_state)."""
        await self._call("update_global_state", body={"scheduler.enabled": enabled})


def to_float(value: Any) -> float:
    try:
        return float(value)
    except TypeError, ValueError:
        return 0.0


def is_success(code: Any) -> bool:
    return code in (0, "0")
