"""Representative overlap witnesses from M2-resolved half-open UTC intervals."""

from datetime import timedelta

from app.domain.feasibility import FeasibilityIssue, IssueDetails
from app.domain.feasibility_temporal import ResolvedActivity


def chronological_activities(
    activities: tuple[ResolvedActivity, ...],
) -> list[ResolvedActivity]:
    """Shared canonical ordering for overlap/travel checks; never sort in place."""
    return sorted(
        activities,
        key=lambda activity: (
            activity.day,
            activity.start_utc,
            activity.end_utc,
            activity.candidate_id,
        ),
    )


def validate_schedule(
    activities: tuple[ResolvedActivity, ...],
) -> tuple[FeasibilityIssue, ...]:
    """Sort a copy, then scan with the maximum previous end for each local day.

    Preconditions: positive, uniquely identified UTC intervals from validate_temporal.
    Schema/timezone validation remains in M1/M2. Empty/singleton resolved subsets
    are supported; they do not establish that a complete itinerary is valid.

    Return one witness per current activity overlapping any previous activity,
    not every overlapping pair. Ties retain the first maximum-end owner in the
    explicit (day, start, end, candidate ID) ordering. Inputs stay unchanged.

    O(n log n) time for sorting and O(n) scan time; O(n) total auxiliary/output
    space. The scan keeps one owner and emits at most one issue per later activity,
    never a pair matrix.
    """
    ordered = chronological_activities(activities)
    issues: list[FeasibilityIssue] = []
    maximum: ResolvedActivity | None = None
    for activity in ordered:
        if maximum is None or maximum.day != activity.day:
            maximum = activity
            continue
        # Invariant: maximum owns the greatest end among this day's prior prefix.
        # Equal endpoints do not overlap under [start, end) semantics.
        if activity.start_utc < maximum.end_utc:
            overlap_seconds = (
                min(activity.end_utc, maximum.end_utc) - activity.start_utc
            ) // timedelta(seconds=1)
            issues.append(
                FeasibilityIssue(
                    code="ACTIVITY_OVERLAP",
                    category="overlap",
                    severity="error",
                    day=activity.day,
                    candidate_ids=(maximum.candidate_id, activity.candidate_id),
                    message="Activity overlaps an earlier activity on this trip day.",
                    details=IssueDetails(actual_seconds=overlap_seconds),
                )
            )
        if activity.end_utc > maximum.end_utc:
            maximum = activity
    return tuple(issues)
