"""Live evaluation gates are tested with fakes; these tests never call Google."""

import json

import pytest

from app.domain.places import PlaceSearch, PlaceSearchResult, PlacesProviderError
from app.providers.fake_places import FakePlacesProvider
from scripts import evaluate_places


def test_default_cli_ignores_live_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "PRIVATE_KEY")
    monkeypatch.setattr(
        evaluate_places, "GooglePlacesProvider", lambda _: pytest.fail("Live provider")
    )
    assert evaluate_places.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "mock"
    assert report["search_attempts"] == 4
    assert report["outbound_attempts"] == 0
    assert report["billing_impact"] == "no_external_calls"
    assert all(
        row["geographic_correctness"] == "manual_review_pending"
        for row in report["cases"]
    )
    # Toronto's Italian keyword does not match the fictional fixture: empty is OK.
    assert report["cases"][1]["returned_count"] == 0
    assert "PRIVATE_KEY" not in json.dumps(report)


@pytest.mark.parametrize(
    "args",
    [
        ["--live-demo"],
        ["--live-demo", "--confirm-four-calls"],
        ["--live-demo", "--confirm-unbilled-demo"],
        ["--confirm-four-calls"],
    ],
)
def test_incomplete_gates_prevent_provider_creation(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(
        evaluate_places, "GooglePlacesProvider", lambda _: pytest.fail("Live provider")
    )
    with pytest.raises(SystemExit) as error:
        evaluate_places.main(args)
    assert error.value.code == 2


@pytest.mark.parametrize("variable", ["CI", "GITHUB_ACTIONS"])
def test_ci_blocks_live_even_with_all_flags(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setenv(variable, "true")
    monkeypatch.setattr(
        evaluate_places, "GooglePlacesProvider", lambda _: pytest.fail("Live provider")
    )
    with pytest.raises(SystemExit) as error:
        evaluate_places.main(
            [
                "--live-demo",
                "--confirm-four-calls",
                "--confirm-unbilled-demo",
            ]
        )
    assert error.value.code == 2


def test_missing_configuration_is_safe(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "PRIVATE_KEY")
    with pytest.raises(SystemExit):
        evaluate_places.main(
            [
                "--live-demo",
                "--confirm-four-calls",
                "--confirm-unbilled-demo",
            ]
        )
    assert "PRIVATE_KEY" not in capsys.readouterr().err


def test_mocked_live_path_is_capped_and_does_not_claim_billing_evidence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[PlaceSearch] = []

    class SyntheticLive:
        def search(self, query: PlaceSearch) -> PlaceSearchResult:
            calls.append(query)
            return PlaceSearchResult("live", "google_places", ())

    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "synthetic-key")
    monkeypatch.setattr(
        evaluate_places, "GooglePlacesProvider", lambda _: SyntheticLive()
    )
    assert (
        evaluate_places.main(
            [
                "--live-demo",
                "--confirm-four-calls",
                "--confirm-unbilled-demo",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert len(calls) == report["outbound_attempts"] == 4
    assert all(query.limit == 5 for query in calls)
    assert report["billing_impact"] == "manual_verification_pending"


def test_failure_stops_immediately_without_leaking_raw_errors() -> None:
    calls: list[PlaceSearch] = []

    class FailingProvider:
        def search(self, query: PlaceSearch) -> PlaceSearchResult:
            calls.append(query)
            raise PlacesProviderError("PROVIDER_TIMEOUT")

    report = evaluate_places.evaluate(FailingProvider(), live=True)
    assert len(calls) == report["outbound_attempts"] == 1
    assert report["all_searches_succeeded"] is False
    rows = report["cases"]
    assert len(rows) == 1
    assert rows[0]["case"] == 1
    assert rows[0]["error_code"] == "PROVIDER_TIMEOUT"


def test_mock_results_cannot_be_misreported_as_live() -> None:
    report = evaluate_places.evaluate(FakePlacesProvider(), live=True)
    assert report["all_searches_succeeded"] is False
    assert report["search_attempts"] == 1
