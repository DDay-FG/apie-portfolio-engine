from __future__ import annotations

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo


US_MARKET_TZ = ZoneInfo("America/New_York")
US_MARKET_OPEN = time(hour=10, minute=0)
US_MARKET_CLOSE = time(hour=15, minute=30)


def is_live_execution_window_open(now: datetime | None = None) -> bool:
    current_time = (now or datetime.now(UTC)).astimezone(US_MARKET_TZ)
    if current_time.weekday() >= 5:
        return False

    market_open = current_time.replace(
        hour=US_MARKET_OPEN.hour,
        minute=US_MARKET_OPEN.minute,
        second=0,
        microsecond=0,
    )
    market_close = current_time.replace(
        hour=US_MARKET_CLOSE.hour,
        minute=US_MARKET_CLOSE.minute,
        second=0,
        microsecond=0,
    )
    return market_open <= current_time <= market_close
