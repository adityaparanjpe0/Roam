"""Proposal acceptance deliberately stops before PR #16 feasibility."""

import json

import pytest

from app.providers.fake_llm import FakeLlmProvider
from app.schemas.itinerary_proposals import PlanningContext
from app.services.proposal_validation import ProposalRejected, accept_proposal
from tests.test_proposal_contracts import context_data


def test_valid_dates_and_references_resolve_without_model_names():
    context = PlanningContext.model_validate(context_data(3, 3))
    proposal = FakeLlmProvider().propose(context).proposal
    assert accept_proposal(proposal.model_dump_json(), context) == proposal


@pytest.mark.parametrize(
    "content,code",
    [
        ("bad", "INVALID_JSON"),
        ('{"days":[],"days":[]}', "INVALID_JSON"),
        ('{"days":[]}', "INVALID_SCHEMA"),
        ("x" * 65537, "OUTPUT_LIMIT"),
        ("\ud800", "INVALID_JSON"),
    ],
)
def test_invalid_content_has_safe_errors(content, code):
    with pytest.raises(ProposalRejected) as error:
        accept_proposal(content, PlanningContext.model_validate(context_data()))
    assert error.value.code == code


@pytest.mark.parametrize(
    "change,code",
    [
        ("date", "TRIP_DATES"),
        ("unknown", "UNKNOWN_CANDIDATE"),
        ("duplicate", "DUPLICATE_CANDIDATE"),
        ("extra", "INVALID_SCHEMA"),
    ],
)
def test_semantic_rejection(change, code):
    context = PlanningContext.model_validate(context_data())
    data = json.loads(FakeLlmProvider().propose(context).proposal.model_dump_json())
    if change == "date":
        data["days"][0]["date"] = "2027-03-02"
    if change == "unknown":
        data["days"][0]["activities"][0]["candidate_id"] = "c_deadbeef"
    if change == "duplicate":
        data["days"][0]["activities"] *= 2
    if change == "extra":
        data["days"][0]["activities"][0]["price"] = "PRIVATE_VALUE"
    with pytest.raises(ProposalRejected) as error:
        accept_proposal(json.dumps(data), context)
    assert error.value.code == code and "PRIVATE_VALUE" not in str(error.value)


def test_overlap_is_left_for_pr16_not_claimed_feasible():
    context = PlanningContext.model_validate(context_data(1, 2))
    data = json.loads(FakeLlmProvider().propose(context).proposal.model_dump_json())
    second = dict(data["days"][0]["activities"][0])
    second["candidate_id"] = "c_00000001"
    data["days"][0]["activities"].append(second)
    assert len(accept_proposal(json.dumps(data), context).days[0].activities) == 2
