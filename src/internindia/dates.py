"""Date helpers for stored job timestamps."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

_INDIA_TZ = ZoneInfo("Asia/Kolkata")


def local_date(value: str) -> date | None:
    if not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(_INDIA_TZ).date()


def age_in_days(value: str, *, now: datetime | None = None) -> int | None:
    seen_date = local_date(value)
    if seen_date is None:
        return None
    current = now or datetime.now(_INDIA_TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=_INDIA_TZ)
    return max(0, (current.astimezone(_INDIA_TZ).date() - seen_date).days)
