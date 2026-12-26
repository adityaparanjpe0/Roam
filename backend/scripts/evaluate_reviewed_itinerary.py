"""Offline, fictional PR #19 qualification. No SQL, live flag or external data."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from app.services import generation_preview, itinerary_proposals, reviewed_discovery
from app.services.itinerary_generation import _Measurements, _plan
from tests.test_itinerary_generation import NOW, profile_for


def evaluate() -> dict[str, object]:
    with TemporaryDirectory() as directory:
        claim, profile = profile_for(Path(directory))
        if profile.model != "mock":
            raise RuntimeError("This evaluation requires mock inference")
        timings: dict[str, float] = {}

        def timed(name, operation):
            def measure(*args, **kwargs):
                start = monotonic()
                result = operation(*args, **kwargs)
                timings[name] = round((monotonic() - start) * 1000, 3)
                return result

            return measure

        # Time the real operations without adding instrumentation to production.
        with (
            patch.object(
                reviewed_discovery,
                "rank_candidates",
                timed("ranking", reviewed_discovery.rank_candidates),
            ),
            patch.object(
                itinerary_proposals,
                "accept_reviewed_proposal",
                timed(
                    "proposal_validation", itinerary_proposals.accept_reviewed_proposal
                ),
            ),
            patch.object(
                generation_preview,
                "repair_reviewed_schedule",
                timed(
                    "feasibility_and_repair",
                    generation_preview.repair_reviewed_schedule,
                ),
            ),
        ):
            start = monotonic()
            metrics = _Measurements(monotonic, start)
            result = _plan(claim, metrics, reviewed=profile, now=lambda: NOW)
            timings["detached_plan"] = round((monotonic() - start) * 1000, 3)

        if (
            result.preview is None
            or result.preview.data_mode != "reviewed"
            or result.preview.model_mode != "mock"
            or not result.preview.validation.save_eligible
            or metrics.counts.get("mock_attempts") != 1
            or metrics.counts.get("external_requests", 0) != 0
        ):
            raise RuntimeError("No eligible fictional preview")
        return {
            "scenario": "fictional-three-day",
            "milliseconds": timings,
            "unknown_costs": result.preview.budget.unknown_cost_count,
            "counts": metrics.counts,
        }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
