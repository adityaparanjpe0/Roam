"""Deterministic, process-local allowances: no sleeps or external services."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import UUID

import pytest

from app.core.places_limits import (
    MAX_TRACKED_USERS,
    PlacesLimitExceeded,
    PlacesRequestLimiter,
)


def fixed_day() -> date:
    return date(2026, 12, 3)


def test_per_user_window_and_expiry() -> None:
    now = [0.0]
    guard = PlacesRequestLimiter(clock=lambda: now[0], day=fixed_day)
    for _ in range(5):
        guard.admit(UUID(int=1), live=False)
    with pytest.raises(PlacesLimitExceeded) as error:
        guard.admit(UUID(int=1), live=False)
    assert error.value.retry_after_seconds == 60
    guard.admit(UUID(int=2), live=False)
    now[0] = 59.5
    with pytest.raises(PlacesLimitExceeded) as error:
        guard.admit(UUID(int=1), live=False)
    assert error.value.retry_after_seconds == 1
    now[0] = 60.0
    guard.admit(UUID(int=1), live=False)


def test_live_limit_is_global_and_resets_on_new_utc_day() -> None:
    today = [date(2026, 12, 3)]
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: today[0])
    for index in range(50):
        guard.admit(UUID(int=index), live=True)
    with pytest.raises(PlacesLimitExceeded):
        guard.admit(UUID(int=51), live=True)
    # The offline path remains available without consuming provider allowance.
    guard.admit(UUID(int=51), live=False)
    today[0] = date(2026, 12, 2)
    with pytest.raises(PlacesLimitExceeded):
        guard.admit(UUID(int=51), live=True)
    today[0] = date(2026, 12, 4)
    guard.admit(UUID(int=51), live=True)


def test_mock_does_not_exhaust_live_allowance() -> None:
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=fixed_day)
    for index in range(100):
        guard.admit(UUID(int=index), live=False)
    for index in range(50):
        guard.admit(UUID(int=index), live=True)


def test_user_rejection_does_not_consume_global_live_allowance() -> None:
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=fixed_day)
    for _ in range(5):
        guard.admit(UUID(int=1), live=False)
    with pytest.raises(PlacesLimitExceeded):
        guard.admit(UUID(int=1), live=True)
    for index in range(50):
        guard.admit(UUID(int=index + 2), live=True)


def test_state_capacity_fails_closed_then_reclaims_expired_users() -> None:
    now = [0.0]
    guard = PlacesRequestLimiter(clock=lambda: now[0], day=fixed_day)
    for index in range(MAX_TRACKED_USERS):
        guard.admit(UUID(int=index), live=False)
    with pytest.raises(PlacesLimitExceeded):
        guard.admit(UUID(int=MAX_TRACKED_USERS), live=False)
    # Capacity pressure must not evict existing active counters.
    for _ in range(4):
        guard.admit(UUID(int=0), live=False)
    with pytest.raises(PlacesLimitExceeded):
        guard.admit(UUID(int=0), live=False)
    now[0] = 60.0
    guard.admit(UUID(int=MAX_TRACKED_USERS), live=False)


@pytest.mark.parametrize("same_user,expected", [(True, 5), (False, 50)])
def test_concurrent_admission_is_atomic(same_user: bool, expected: int) -> None:
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=fixed_day)

    def attempt(index: int) -> bool:
        try:
            guard.admit(UUID(int=1 if same_user else index), live=True)
            return True
        except PlacesLimitExceeded:
            return False

    with ThreadPoolExecutor(max_workers=12) as pool:
        accepted = list(pool.map(attempt, range(100)))
    assert sum(accepted) == expected


def test_new_process_guard_has_new_allowance() -> None:
    first = PlacesRequestLimiter(clock=lambda: 0.0, day=fixed_day)
    for _ in range(5):
        first.admit(UUID(int=1), live=False)
    with pytest.raises(PlacesLimitExceeded):
        first.admit(UUID(int=1), live=False)
    PlacesRequestLimiter(clock=lambda: 0.0, day=fixed_day).admit(
        UUID(int=1), live=False
    )
