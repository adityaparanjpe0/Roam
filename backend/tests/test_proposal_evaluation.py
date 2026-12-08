"""Smoke gates and reusable metrics are tested with synthetic providers only."""

import json

import pytest
from pydantic import SecretStr

from app.core.llm_config import LlmSettings
from app.core.llm_limits import GenerationGuard
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import GroqAccess, LlmProviderError, LlmResponse
from scripts import evaluate_itinerary_proposals as runner

FLAGS = ["--live-groq", "--confirm-three-requests", "--confirm-free-account"]


def test_remaining_two_selection_and_pause(monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    contexts = [c for _, c in runner.scenarios()[1:3]]
    calls, waits, now = [], [], [0.0]

    class Stub:
        def generate(self, prepared):
            context = contexts[len(calls)]
            calls.append(prepared)
            return LlmResponse(
                FakeLlmProvider().propose(context).proposal.model_dump_json(),
                LlmSettings().model,
                None,
                None,
            )

    def pause(seconds):
        waits.append(seconds)
        now[0] += seconds

    report = runner.evaluate(
        access=GroqAccess(
            app_env="development", approved=True, api_key=SecretStr("synthetic-key")
        ),
        provider=Stub(),
        guard=GenerationGuard(clock=lambda: now[0]),
        pause=pause,
        remaining_two_requests=True,
        show_proposals=True,
    )
    assert len(calls) == report["provider_requests"] == 2
    assert [r["scenario"] for r in report["cases"]] == [
        "food_culture",
        "unknown_information",
    ]
    assert waits == [61] and report["rates"]["accepted"] == 1


def test_opt_in_display_contains_only_accepted_synthetic_proposals(monkeypatch, capsys):
    monkeypatch.setenv("GROQ_API_KEY", "PRIVATE_KEY")
    assert runner.main(["--show-proposals"]) == 0
    text = capsys.readouterr().out
    report = json.loads(text)
    assert all("synthetic_proposal" in row for row in report["cases"])
    assert "PRIVATE_KEY" not in text and report["provider_requests"] == 0


def test_offline_ignores_live_env_and_restores_it(monkeypatch, capsys):
    monkeypatch.setenv("LLM_MODE", "unapproved")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "PRIVATE_KEY")
    monkeypatch.setattr(
        runner, "GroqLlmProvider", lambda *a: pytest.fail("No live provider")
    )
    assert runner.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["provider_requests"] == 0 and report["started_cases"] == 8
    assert report["rates"]["accepted"] == 1
    assert "PRIVATE_KEY" not in json.dumps(report)
    import os

    assert os.environ["LLM_MODE"] == "unapproved"


@pytest.mark.parametrize(
    "args",
    [
        ["--live-groq"],
        ["--live-groq", "--confirm-three-requests"],
        ["--confirm-free-account"],
    ],
)
def test_missing_acknowledgments_reject_before_provider(monkeypatch, args):
    monkeypatch.setattr(
        runner, "GroqLlmProvider", lambda *a: pytest.fail("No live provider")
    )
    with pytest.raises(SystemExit):
        runner.main(args)


@pytest.mark.parametrize("flag", ["CI", "GITHUB_ACTIONS"])
def test_ci_refuses_live(monkeypatch, flag):
    monkeypatch.setenv(flag, "true")
    with pytest.raises(SystemExit):
        runner.main(FLAGS)


@pytest.mark.parametrize("failure", [None, "timeout", "unknown_candidate"])
def test_mocked_live_attempts_metrics_and_stop(monkeypatch, failure):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    contexts = [c for _, c in runner.scenarios()[:3]]
    calls = []
    waits = []

    class Stub:
        def generate(self, prepared):
            index = len(calls)
            calls.append(prepared)
            if failure == "timeout":
                raise LlmProviderError("TIMEOUT")
            content = (
                FakeLlmProvider().propose(contexts[index]).proposal.model_dump_json()
            )
            if failure == "unknown_candidate":
                content = content.replace("c_00000000", "c_deadbeef")
            return LlmResponse(content, LlmSettings().model, None, None)

    access = GroqAccess(
        app_env="development", approved=True, api_key=SecretStr("synthetic-key")
    )
    now = [0.0]

    def pause(seconds):
        waits.append(seconds)
        now[0] += seconds

    report = runner.evaluate(
        access=access,
        provider=Stub(),
        pause=pause,
        guard=GenerationGuard(clock=lambda: now[0]),
    )
    assert len(calls) == report["provider_requests"] == (1 if failure else 3)
    assert len(waits) == (0 if failure else 2)
    assert report["billing_impact"] == "manual_verification_pending"
    assert report["rates"]["accepted"] == (0 if failure else 1)
    if failure == "unknown_candidate":
        assert report["unsupported_reference_rate"] == 1
    if failure == "timeout":
        assert report["unsupported_reference_rate"] is None
