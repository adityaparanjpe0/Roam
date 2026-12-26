import json
from pathlib import Path

import pytest

from app.providers.reviewed_places import PlaceSourceRecord, load_reviewed_places
from scripts.import_reviewed_places import main
from tests.test_reviewed_places import (
    NOW,
    destination_fixture,
    make_review,
    provenance,
    source_row,
)


def args_for(
    tmp_path: Path,
    rows: list[dict[str, object]],
    *,
    output: str = "catalog.json",
    destination_id: str = "fictional-borough",
) -> list[str]:
    source = tmp_path / "input.jsonl"
    source.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return [
        "--destination",
        destination_id,
        "--input",
        str(source),
        "--review",
        str(tmp_path / "review.json"),
        "--output",
        str(tmp_path / output),
        "--version",
        "test-v1",
    ]


def test_reordered_inputs_and_duplicates_produce_identical_catalogs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    destination = destination_fixture()
    one, two = source_row(), source_row("fixture-02")
    review = make_review(destination, one, two)
    (tmp_path / "review.json").write_text(review.model_dump_json(), encoding="utf-8")
    assert (
        main(
            args_for(tmp_path, [one, two, one]), destinations=(destination,), as_of=NOW
        )
        == 0
    )
    summary = json.loads(capsys.readouterr().out)
    assert (summary["processed"], summary["accepted"], summary["exact_duplicates"]) == (
        3,
        2,
        1,
    )
    assert summary["category_distribution"] == {"museum": 2}
    assert summary["unknown_cost"] == summary["unknown_availability"] == 2
    second = args_for(tmp_path, [two, one], output="reordered.json")
    assert main(second, destinations=(destination,), as_of=NOW) == 0
    path = tmp_path / "catalog.json"
    assert path.read_bytes() == (tmp_path / "reordered.json").read_bytes()
    places = load_reviewed_places(path, destination, review=review, as_of=NOW).places
    assert all(
        place.source.cost is None and place.source.hours is None for place in places
    )
    original = PlaceSourceRecord.model_validate_json(json.dumps(one))
    changed = PlaceSourceRecord.model_validate_json(
        json.dumps(
            source_row(
                name="Updated label",
                provenance=provenance("fixture-01") | {"version": "2"},
            )
        )
    )
    assert original.candidate_id == changed.candidate_id


def test_second_destination_dry_run_and_no_overwrite(tmp_path: Path) -> None:
    destination = destination_fixture("other-fictional-city")
    row = source_row(destination_id=destination.destination_id)
    review = make_review(destination, row)
    (tmp_path / "review.json").write_text(review.model_dump_json(), encoding="utf-8")
    args = args_for(tmp_path, [row], destination_id=destination.destination_id)
    output = tmp_path / "catalog.json"
    assert main([*args, "--validate-only"], destinations=(destination,), as_of=NOW) == 0
    assert not output.exists()
    assert main(args, destinations=(destination,), as_of=NOW) == 0
    original = output.read_bytes()
    assert main(args, destinations=(destination,), as_of=NOW) == 1
    assert output.read_bytes() == original


@pytest.mark.parametrize(
    "problem",
    [
        "coordinates",
        "boundary",
        "destination",
        "required",
        "grants",
        "invalid_origin",
        "unsupported_category",
        "conflict",
        "candidate_collision",
        "near_duplicate",
        "unauthorized",
        "tampered_values",
        "invalid_hours",
    ],
)
def test_invalid_input_reports_failure_and_preserves_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    problem: str,
) -> None:
    fixture = destination_fixture()
    original = source_row()
    review = make_review(fixture, original)
    row = dict(original)
    rows = [row]
    if problem == "coordinates":
        row["coordinates"] = {"latitude": 91.0, "longitude": 1.5}
    elif problem == "boundary":
        row["coordinates"] = {"latitude": 3.0, "longitude": 1.5}
    elif problem == "destination":
        row["destination_id"] = "other-city"
    elif problem == "required":
        del row["name"]
    elif problem == "grants":
        row["permissions"] = ["persist", "inference"]
    elif problem == "invalid_origin":
        row["provenance"] = provenance("fixture-01", "google")
    elif problem == "unsupported_category":
        row["source_category"] = "not-mapped"
    elif problem == "conflict":
        rows.append(original | {"name": "Conflicting name"})
    elif problem in ("candidate_collision", "near_duplicate"):
        rows.append(source_row("fixture-02"))
        if problem == "candidate_collision":
            monkeypatch.setattr(
                PlaceSourceRecord, "candidate_id", property(lambda _: "c_collision")
            )
        else:
            rows[1]["name"] = row["name"]
        review = make_review(fixture, *rows)
    elif problem == "unauthorized":
        review = review.model_copy(update={"grants": review.grants[:1]})
    elif problem == "invalid_hours":
        row["hours"] = dict(
            provenance=provenance("hours", "application_estimate"),
            days=[dict(date="2027-01-02", status="known", intervals=[])],
        )
    else:
        row["name"] = "Unreviewed content with matching provenance"

    (tmp_path / "review.json").write_text(review.model_dump_json(), encoding="utf-8")
    args = args_for(tmp_path, rows)
    output = tmp_path / "catalog.json"
    output.write_bytes(b"existing catalog")
    assert main(args, destinations=(fixture,), as_of=NOW) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["failures"]
    if problem != "tampered_values":
        assert summary["rejected"] > 0
    assert output.read_bytes() == b"existing catalog"


@pytest.mark.parametrize("mode", [[], ["--dry-run"]])
def test_default_registry_never_uses_synthetic_fixture_coverage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: list[str]
) -> None:
    other = destination_fixture("chicago-us-il")
    row = source_row(destination_id=other.destination_id)
    review = make_review(other, row)
    (tmp_path / "review.json").write_text(review.model_dump_json(), encoding="utf-8")
    assert (
        main(
            [*args_for(tmp_path, [row], destination_id=other.destination_id), *mode],
            as_of=NOW,
        )
        == 1
    )
    summary = json.loads(capsys.readouterr().out)
    assert summary["processed"] == summary["accepted"] == summary["rejected"] == 0
    assert summary["failures"] == ["Reviewed geographic coverage is unavailable."]
    assert not (tmp_path / "catalog.json").exists()


def test_prior_snapshot_diff_is_by_stable_candidate_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = destination_fixture()
    manifest = tmp_path / "review.json"
    first, removed = source_row(), source_row("fixture-02")
    original = make_review(fixture, first, removed)
    manifest.write_text(original.model_dump_json(), encoding="utf-8")
    assert (
        main(args_for(tmp_path, [first, removed]), destinations=(fixture,), as_of=NOW)
        == 0
    )
    capsys.readouterr()
    prior = tmp_path / "catalog.json"
    prior_bytes = prior.read_bytes()
    changed, added = first | {"name": "Renamed fixture"}, source_row("fixture-03")
    updated = make_review(fixture, changed, added).model_copy(
        update={"catalog_version": "test-v2"}
    )
    manifest.write_text(updated.model_dump_json(), encoding="utf-8")
    args = args_for(tmp_path, [changed, added], output="next.json")
    args[-1] = "test-v2"
    assert (
        main(
            [*args, "--previous", str(prior), "--dry-run"],
            destinations=(fixture,),
            as_of=NOW,
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["changes"] == {
        "added": 1,
        "removed": 1,
        "changed": 1,
    }
    assert prior.read_bytes() == prior_bytes
    assert not (tmp_path / "next.json").exists()


def test_malformed_json_and_duplicate_keys_are_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = destination_fixture()
    row = source_row()
    manifest = tmp_path / "review.json"
    manifest.write_text(make_review(fixture, row).model_dump_json(), encoding="utf-8")
    args = args_for(tmp_path, [row])
    source = tmp_path / "input.jsonl"
    duplicate_key = '{"name":"Hidden value",' + json.dumps(row)[1:]
    source.write_text(duplicate_key + '\n{"name":\n', encoding="utf-8")
    assert main(args, destinations=(fixture,), as_of=NOW) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["rejected"] == 2
    assert len(summary["failures"]) == 2
    assert not (tmp_path / "catalog.json").exists()
