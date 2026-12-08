"""Time-choice clarification reaches wire while validators remain unchanged."""

import json

import httpx
from pydantic import SecretStr

from app.core.llm_config import LlmSettings
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import GroqAccess, GroqLlmProvider
from app.services.proposal_context import PROMPT_VERSION, prepare_proposal
from app.services.proposal_validation import accept_proposal
from scripts.evaluate_itinerary_proposals import scenarios


def test_v2_time_descriptions_and_instructions_reach_wire():
    context = scenarios()[0][1]
    prepared = prepare_proposal(context)
    assert prepared.prompt_version == PROMPT_VERSION == "itinerary-proposal-v2"
    assert "planning choices" in prepared.system_message
    assert "remain unknown" in prepared.system_message
    assert '"start_time":"09:00"' in prepared.system_message

    def handler(request):
        payload = json.loads(request.content)
        assert payload["messages"][0]["content"] == prepared.system_message
        fields = payload["response_format"]["json_schema"]["schema"]["$defs"][
            "ActivityProposalModel"
        ]["properties"]
        for name in ("start_time", "end_time"):
            assert fields[name]["type"] == "string"
            assert "HH:MM" in fields[name]["description"]
            assert "Never unknown" in fields[name]["description"]
            assert "pattern" not in fields[name]
        assert payload["response_format"]["json_schema"]["strict"] is True
        return httpx.Response(
            200,
            json={
                "model": LlmSettings().model,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": FakeLlmProvider()
                            .propose(context)
                            .proposal.model_dump_json(),
                        },
                    }
                ],
            },
        )

    provider = GroqLlmProvider(
        GroqAccess(
            app_env="development", approved=True, api_key=SecretStr("synthetic-key")
        ),
        LlmSettings(),
        transport=httpx.MockTransport(handler),
    )
    assert accept_proposal(provider.generate(prepared).content, context)


def test_smoke_envelopes_still_fit_reference_reservation():
    for _, context in scenarios()[:3]:
        prepared = prepare_proposal(context)
        assert prepared.fits_reference_free_tpm
        assert prepared.conservative_token_reservation <= 8000
        assert (
            prepared.conservative_token_reservation == prepared.input_bytes + 4096 + 512
        )
