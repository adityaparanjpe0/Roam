"""Small atomic process-local guard, not a durable quota or spending cap."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from math import ceil
from threading import Lock
from time import monotonic
from uuid import UUID

SEARCHES_PER_USER_MINUTE = 5
LIVE_ATTEMPTS_PER_DAY = 50
MAX_TRACKED_USERS = 1024
WINDOW_SECONDS = 60.0


def utc_day() -> date:
    return datetime.now(UTC).date()


class PlacesLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__("Place search limit reached. Try again later.")


@dataclass
class _UserWindow:
    expires_at: float
    count: int


class PlacesRequestLimiter:
    """Fixed user windows and a UTC-day live counter, updated under one lock."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = monotonic,
        day: Callable[[], date] = utc_day,
    ) -> None:
        self._clock = clock
        self._day = day
        self._lock = Lock()
        self._users: dict[UUID, _UserWindow] = {}
        self._live_day: date | None = None
        self._live_attempts = 0

    def admit(self, user_id: UUID, *, live: bool) -> None:
        """Reserve before provider I/O; failures do not refund a reservation."""
        with self._lock:
            now = self._clock()
            self._users = {
                key: window
                for key, window in self._users.items()
                if window.expires_at > now
            }
            today = self._day()
            if self._live_day is None or today > self._live_day:
                self._live_day = today
                self._live_attempts = 0
            window = self._users.get(user_id)
            if window is not None and window.count >= SEARCHES_PER_USER_MINUTE:
                raise PlacesLimitExceeded(max(1, ceil(window.expires_at - now)))
            if window is None and len(self._users) >= MAX_TRACKED_USERS:
                # Do not evict active users and let them bypass their allowance.
                raise PlacesLimitExceeded(ceil(WINDOW_SECONDS))
            if live and self._live_attempts >= LIVE_ATTEMPTS_PER_DAY:
                # Conservative wait hint; the live allowance resets on a new UTC day.
                raise PlacesLimitExceeded(86_400)
            if window is None:
                window = _UserWindow(now + WINDOW_SECONDS, 0)
                self._users[user_id] = window
            window.count += 1
            if live:
                self._live_attempts += 1
