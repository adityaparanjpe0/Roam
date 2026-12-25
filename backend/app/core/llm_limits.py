"""Single-process conservative attempt/token reservation; not a spending cap."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from threading import Lock
from time import monotonic

MAX_RESERVED_UNITS = 8000


class GenerationLimitError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__("Generation admission failed: " + code)


class GenerationGuard:
    def __init__(
        self,
        *,
        clock: Callable[[], float] = monotonic,
        day: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._clock, self._day = clock, day
        self._flight = Lock()
        self._window_start = 0.0
        self._window_attempts = self._window_tokens = self._daily_attempts = 0
        self._date: date | None = None

    @contextmanager
    def reserve(self, tokens: int) -> Iterator[None]:
        if type(tokens) is not int or not 0 < tokens <= MAX_RESERVED_UNITS:
            raise GenerationLimitError("INPUT_CAPACITY")
        if not self._flight.acquire(blocking=False):
            raise GenerationLimitError("BUSY")
        try:
            now, today = self._clock(), self._day()
            if self._date is None or today > self._date:
                self._date, self._daily_attempts = today, 0
            if not self._window_attempts or now >= self._window_start + 60:
                self._window_start = now
                self._window_attempts = self._window_tokens = 0
            if (
                self._daily_attempts >= 10
                or self._window_attempts >= 2
                or self._window_tokens + tokens > MAX_RESERVED_UNITS
            ):
                raise GenerationLimitError("ALLOWANCE_EXHAUSTED")
            self._daily_attempts += 1
            self._window_attempts += 1
            self._window_tokens += tokens
            yield  # No refund on success/failure; reasoning already reserved.
        finally:
            self._flight.release()
