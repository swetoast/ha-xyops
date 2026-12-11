"""Next scheduled run of an xyOps event from its triggers (docs/triggers.md).

Launching triggers: schedule (cron-like, weekdays 0 = Sunday, negative days count from the month's end),
interval and single. Range and blackout limit when they may launch. The "every Nth" modifier keeps its
counter inside xyOps, so it is not taken into account.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta
import math
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HORIZON_DAYS = 400


def _enabled(triggers: Any, kind: str) -> list[dict[str, Any]]:
    return [
        t
        for t in triggers or []
        if isinstance(t, dict) and t.get("type") == kind and t.get("enabled")
    ]


def is_scheduled(triggers: Any) -> bool:
    return any(_enabled(triggers, kind) for kind in ("schedule", "interval", "single"))


def _schedule_next(trigger: dict[str, Any], after: datetime, default_zone) -> datetime | None:
    try:
        zone = ZoneInfo(trigger["timezone"]) if trigger.get("timezone") else default_zone
    except ZoneInfoNotFoundError, ValueError:  # unknown zone name: use the default
        zone = default_zone
    local = after.astimezone(zone).replace(second=0, microsecond=0) + timedelta(minutes=1)
    sel = {
        k: set(trigger[k])
        for k in ("years", "months", "days", "weekdays", "hours", "minutes")
        if isinstance(trigger.get(k), list) and trigger[k]
    }
    hours = sorted(sel.get("hours", range(24)))
    minutes = sorted(sel.get("minutes", range(60)))
    day = local.replace(hour=0, minute=0)
    for _ in range(HORIZON_DAYS):
        if "days" in sel:
            last = calendar.monthrange(day.year, day.month)[1]
            day_ok = day.day in sel["days"] or (day.day - last - 1) in sel["days"]
        else:
            day_ok = True
        if (
            day_ok
            and ("years" not in sel or day.year in sel["years"])
            and ("months" not in sel or day.month in sel["months"])
            and ("weekdays" not in sel or (day.weekday() + 1) % 7 in sel["weekdays"])
        ):
            for hour in hours:
                for minute in minutes:
                    candidate = day.replace(hour=hour, minute=minute)
                    if candidate >= local:
                        return candidate
        day = (day + timedelta(days=1)).replace(hour=0, minute=0)
    return None


def _allowed(moment: datetime, triggers: Any) -> bool:
    ts = moment.timestamp()
    for r in _enabled(triggers, "blackout"):
        if float(r.get("start") or 0) <= ts <= float(r.get("end") or 0):
            return False
    ranges = _enabled(triggers, "range")
    return not ranges or any(
        float(r.get("start") or 0) <= ts <= float(r.get("end") or math.inf) for r in ranges
    )


def next_run(triggers: Any, after: datetime, default_zone=None) -> datetime | None:
    """First launch after ``after`` (timezone-aware), or None for on-demand events."""
    zone = default_zone or after.tzinfo
    found: list[datetime] = []
    for trigger in _enabled(triggers, "schedule"):
        start = after
        for _ in range(50):  # step past launches that a blackout or range forbids
            candidate = _schedule_next(trigger, start, zone)
            if candidate is None:
                break
            if _allowed(candidate, triggers):
                found.append(candidate)
                break
            start = candidate
    for trigger in _enabled(triggers, "interval"):
        begin, step = float(trigger.get("start") or 0), float(trigger.get("duration") or 0)
        if step > 0:
            ts = max(begin, begin + math.floor((after.timestamp() - begin) / step + 1) * step)
            for _ in range(1000):
                candidate = datetime.fromtimestamp(ts, tz=zone)
                if _allowed(candidate, triggers):
                    found.append(candidate)
                    break
                ts += step
    for trigger in _enabled(triggers, "single"):
        candidate = datetime.fromtimestamp(float(trigger.get("epoch") or 0), tz=zone)
        if candidate > after and _allowed(candidate, triggers):
            found.append(candidate)
    return min(found) if found else None
