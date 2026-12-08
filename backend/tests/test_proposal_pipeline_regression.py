"""Full mocked Groq envelope → content → Pydantic acceptance regression."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.core.llm_config import LlmSettings
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import GroqAccess, GroqLlmProvider, LlmResponse
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.proposal_context import prepare_proposal
from app.services.proposal_validation import ProposalRejected, accept_proposal
from scripts import evaluate_itinerary_proposals as runner


@pytest.mark.parametrize(
    "defect",
    [
        None,
        "unknown_times",
        "time_seconds",
        "candidate_format",
        "empty_activities",
        "interval",
    ],
)
def test_complete_provider_json_pipeline(defect):
    context = runner.scenarios()[0][1]
    body = json.loads(FakeLlmProvider().propose(context).proposal.model_dump_json())
    activity = body["days"][0]["activities"][0]
    if defect == "unknown_times":
        activity["start_time"] = activity["end_time"] = "unknown"
    if defect == "time_seconds":
        activity["start_time"] = "09:00:00"
    if defect == "candidate_format":
        activity["candidate_id"] = "candidate-001"
    if defect == "empty_activities":
        body["days"][0]["activities"] = []
    if defect == "interval":
        activity["end_time"] = "08:00"
    content = json.dumps(body)

    def handler(request):
        payload = json.loads(request.content)
        assert payload["response_format"]["type"] == "json_schema"
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert (
            payload["response_format"]["json_schema"]["schema"]
            == prepare_proposal(context).response_schema
        )
        return httpx.Response(
            200,
            json={
                "model": LlmSettings().model,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
            },
        )

    adapter = GroqLlmProvider(
        GroqAccess(
            app_env="development", approved=True, api_key=SecretStr("synthetic-key")
        ),
        LlmSettings(),
        transport=httpx.MockTransport(handler),
    )
    output = adapter.generate(prepare_proposal(context))
    if defect:
        with pytest.raises(ProposalRejected) as error:
            accept_proposal(output.content, context)
        assert error.value.code == "INVALID_SCHEMA" and error.value.issues
        assert all(set(issue) == {"loc", "type"} for issue in error.value.issues)
    else:
        assert ItineraryProposalModel.model_validate(
            json.loads(content)
        ) == ItineraryProposalModel.model_validate_json(content)
        assert (
            accept_proposal(output.content, context).days[0].date
            == context.preferences.start_date
        )


def test_diagnostic_one_case_redacts_key_and_keeps_exact_safe_error_path(monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    calls = []

    class Stub:
        def generate(self, prepared):
            calls.append(prepared)
            data = json.loads(
                FakeLlmProvider()
                .propose(runner.scenarios()[0][1])
                .proposal.model_dump_json()
            )
            data["days"][0]["activities"][0]["start_time"] = "09:00:00"
            data["PRIVATE_KEY"] = "synthetic-key"
            return LlmResponse(json.dumps(data), LlmSettings().model, None, None)

    report = runner.evaluate(
        access=GroqAccess(
            app_env="development", approved=True, api_key=SecretStr("synthetic-key")
        ),
        provider=Stub(),
        diagnostic_one_request=True,
        pause=lambda _: pytest.fail("One request only"),
    )
    assert (
        len(calls) == report["provider_requests"] == 1 and report["planned_cases"] == 1
    )
    text = json.dumps(report)
    assert "synthetic-key" not in text and "[REDACTED]" in text
    issues = report["cases"][0]["validation_issues"]
    assert any(
        i["loc"] == ["days", 0, "activities", 0, "start_time"]
        and i["type"] == "value_error"
        for i in issues
    )
    assert any(i["loc"] == ["unknown_field"] for i in issues)


def test_raw_diagnostics_not_available_in_default_report(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    assert "synthetic_output_json" not in json.dumps(runner.evaluate())
