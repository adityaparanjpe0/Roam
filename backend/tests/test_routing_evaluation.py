"""Evaluator permission/cost guards run against fakes, never real providers."""

import json
from datetime import UTC, datetime

import pytest

from app.domain.routing import RouteEstimate, RouteQuery, RoutingProviderError
from app.providers.fake_routes import FakeRoutesProvider
from scripts import evaluate_routes

FLAGS = ["--live-demo", "--confirm-five-calls", "--confirm-unbilled-demo"]


def test_default_cli_stays_offline_with_live_env_and_in_ci(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "PRIVATE_KEY")
    monkeypatch.setattr(
        evaluate_routes, "GoogleRoutesProvider", lambda _: pytest.fail("Live")
    )
    assert evaluate_routes.main([]) == 0
    text = capsys.readouterr().out
    report = json.loads(text)
    assert report["mode"] == "mock"
    assert report["estimate_attempts"] == 5
    assert report["outbound_attempts"] == report["request_units_upper_bound"] == 0
    assert report["available_route_count"] == 4
    assert report["unavailable_route_count"] == 1
    assert report["route_retrieval_rate"] == 0.8
    assert report["billing_impact"] == "no_external_calls"
    for private in (
        "PRIVATE_KEY",
        "distance_meters",
        "duration_seconds",
        "latitude",
        "origin_id",
    ):
        assert private not in text


@pytest.mark.parametrize(
    "args",
    [
        ["--live-demo"],
        ["--live-demo", "--confirm-five-calls"],
        ["--live-demo", "--confirm-unbilled-demo"],
        ["--confirm-five-calls"],
        ["--confirm-unbilled-demo"],
    ],
)
def test_incomplete_gates_never_construct_live_provider(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(
        evaluate_routes, "GoogleRoutesProvider", lambda _: pytest.fail("Live")
    )
    with pytest.raises(SystemExit) as error:
        evaluate_routes.main(args)
    assert error.value.code == 2


@pytest.mark.parametrize("flag", ["CI", "GITHUB_ACTIONS"])
def test_ci_blocks_live_despite_all_acknowledgments(
    monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv(flag, "true")
    monkeypatch.setattr(
        evaluate_routes, "GoogleRoutesProvider", lambda _: pytest.fail("Live")
    )
    with pytest.raises(SystemExit) as error:
        evaluate_routes.main(FLAGS)
    assert error.value.code == 2


def test_missing_live_configuration_never_exposes_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "PRIVATE_KEY")
    monkeypatch.setattr(
        evaluate_routes, "GoogleRoutesProvider", lambda _: pytest.fail("Live")
    )
    with pytest.raises(SystemExit):
        evaluate_routes.main(FLAGS)
    assert "PRIVATE_KEY" not in capsys.readouterr().err


def test_mocked_live_path_makes_at_most_five_attempts_without_billing_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[RouteQuery] = []

    class SyntheticLive:
        def estimate(self, query: RouteQuery) -> RouteEstimate:
            calls.append(query)
            available = len(calls) != 5
            return RouteEstimate(
                query.origin.location_id,
                query.destination.location_id,
                query.travel_mode,
                "available" if available else "unavailable",
                1100 if available else None,
                841 if available else None,
                "google_routes",
                "live",
                False,
                datetime(2026, 12, 4, tzinfo=UTC),
                (
                    "ESTIMATE_NOT_GUARANTEE",
                    "WALKING_ROUTE_BETA"
                    if query.travel_mode == "walking"
                    else "NO_LIVE_TRAFFIC",
                ),
            )

    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "synthetic-key")
    monkeypatch.setattr(
        evaluate_routes, "GoogleRoutesProvider", lambda _: SyntheticLive()
    )
    assert evaluate_routes.main(FLAGS) == 0
    report = json.loads(capsys.readouterr().out)
    assert (
        len(calls)
        == report["outbound_attempts"]
        == report["request_units_upper_bound"]
        == 5
    )
    assert report["all_queries_completed"] is True
    assert report["unavailable_route_count"] == 1
    assert (
        report["billing_impact"]
        == report["actual_provider_usage"]
        == "manual_verification_pending"
    )
    assert all(
        row["mode_and_measurement_review"] == "manual_review_pending"
        for row in report["cases"]
    )


def test_provider_failure_stops_without_retry_or_fallback() -> None:
    calls: list[RouteQuery] = []

    class Failing:
        def estimate(self, query: RouteQuery) -> RouteEstimate:
            calls.append(query)
            raise RoutingProviderError("PROVIDER_TIMEOUT")

    report = evaluate_routes.evaluate(Failing(), live=True)
    assert len(calls) == report["estimate_attempts"] == 1
    assert report["all_queries_completed"] is False
    assert report["cases"][0]["error_code"] == "PROVIDER_TIMEOUT"


def test_mock_results_cannot_pass_as_real_routing() -> None:
    report = evaluate_routes.evaluate(FakeRoutesProvider(), live=True)
    assert report["all_queries_completed"] is False
    assert report["estimate_attempts"] == 1


def test_default_modes_and_fixture_cases_are_bounded() -> None:
    for live in (False, True):
        queries = evaluate_routes.evaluation_cases(live=live)
        assert len(queries) == 5
        assert {q.travel_mode for q in queries} == {"walking", "driving"}
