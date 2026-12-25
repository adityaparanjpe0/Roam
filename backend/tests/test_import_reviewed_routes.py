"""Synthetic, in-memory OSRM-shaped inputs only; no Chicago measurements."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from app.providers.reviewed_places import (
    CatalogValidation,
    ReviewedCatalog,
    canonical_bytes,
)
from app.providers.reviewed_routes import ReviewedRoutes
from scripts.import_reviewed_routes import main
from tests.test_reviewed_places import (
    NOW,
    destination_fixture,
    make_review,
    review_grant,
)
from tests.test_reviewed_routes import estimate, fixture_place, grant


def inputs(tmp_path: Path) -> tuple[list[str], dict[str, Any], list[str]]:
    destination = destination_fixture()
    points = [fixture_place(f"fixture-{i}", 1.51 + i / 100) for i in range(6)]
    review = make_review(destination, *(p.model_dump(mode="json") for p in points))
    validation = CatalogValidation.prepare(destination, review, NOW)
    catalog = validation.assemble(tuple(validation.normalize(p) for p in points))
    (tmp_path / "catalog").write_bytes(canonical_bytes(catalog.model_dump(mode="json")))
    (tmp_path / "review").write_text(review.model_dump_json(), encoding="utf-8")
    ids = [p.candidate_id for p in points]
    args = [
        "--catalog",
        str(tmp_path / "catalog"),
        "--catalog-review",
        str(tmp_path / "review"),
        "--route-review",
        str(tmp_path / "manifest"),
        "--output",
        str(tmp_path / "out"),
    ]
    source = estimate()
    build = source["build"]
    assert isinstance(build, dict) and isinstance(source["provenance"], dict)
    manifest: dict[str, Any] = {
        "max_snap_meters": 10.0,
        "destination_id": catalog.destination_id,
        "catalog_version": catalog.catalog_version,
        "catalog_sha256": catalog.source_sha256,
        "grant": review_grant(source["provenance"], "walking_leg"),
        "batches": [],
        **{
            key: build[key]
            for key in (
                "engine",
                "engine_version",
                "profile",
                "profile_version",
                "extract_sha256",
                "built_at",
            )
        },
    }
    for start in (0, 2, 4):
        pair = points[start : start + 2]
        waypoints = [
            {
                "location": [p.coordinates.longitude, p.coordinates.latitude],
                "distance": 1.0,
            }
            for p in pair
        ]
        data = canonical_bytes(
            {
                "code": "Ok",
                "sources": waypoints,
                "destinations": waypoints,
                "durations": [[0, 120.2 + start], [None if start == 0 else 170, 0]],
            }
        )
        file = tmp_path / f"batch-{start}"
        file.write_bytes(data)
        manifest["batches"].append(
            {
                "sha256": sha256(data).hexdigest(),
                "candidates": ids[start : start + 2],
                "request_points": [p.coordinates.model_dump() for p in pair],
            }
        )
        args.extend(["--table", str(file)])
        args.extend(["--day", *ids[start : start + 2]])
    return args, manifest, ids


def run(tmp_path: Path, args: list[str], manifest: dict[str, Any]) -> int:
    (tmp_path / "manifest").write_bytes(canonical_bytes(manifest))
    return main(args, destinations=(destination_fixture(),), as_of=NOW)


def test_offline_three_day_fixture_and_reviewed_publication(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args, manifest, ids = inputs(tmp_path)
    output = tmp_path / "out"
    assert run(tmp_path, [*args, "--dry-run"], manifest) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["candidates"] == 6 and report["possible"] == 30
    assert report["available"] == 5 and report["missing"] == 25
    assert report["disconnected"] == 1 and report["unsampled"] == 24
    assert report["coverage_percent"] == pytest.approx(100 * 5 / 30)
    assert report["demo_required"] == 3 and report["demo_unavailable"] == []
    assert report["no_inbound"] == [ids[0]] and report["no_outbound"] == [ids[1]]
    assert not output.exists()
    assert run(tmp_path, args, manifest) == 1
    assert not output.exists()
    manifest["approved_sha256"] = report["sha256"]
    assert run(tmp_path, args, manifest) == 0
    original = output.read_bytes()
    assert run(tmp_path, args, manifest) == 1
    assert output.read_bytes() == original
    args[args.index("--output") + 1] = str(tmp_path / "second")
    tables = [i + 1 for i, arg in enumerate(args) if arg == "--table"]
    args[tables[0]], args[tables[2]] = args[tables[2]], args[tables[0]]
    assert run(tmp_path, args, manifest) == 0
    assert original == (tmp_path / "second").read_bytes()
    catalog = ReviewedCatalog.model_validate_json((tmp_path / "catalog").read_bytes())
    policy = grant(True)
    routes = ReviewedRoutes(
        output,
        catalog,
        approved_sha256=report["sha256"],
        policies={policy.provenance: policy},
    )
    forward = routes.lookup((ids[0], ids[1], "walking"), as_of=NOW)
    assert forward.evidence is not None and forward.evidence.duration_seconds == 121
    assert forward.evidence.classification == "engine_estimate"
    assert routes.lookup((ids[1], ids[0], "walking"), as_of=NOW).status == "missing"


@pytest.mark.parametrize(
    "case",
    [
        "invalid_cell",
        "bad_snap",
        "fallback",
        "duplicate",
        "wrong_order",
        "bad_shape",
        "wrong_catalog",
        "source",
        "permission",
        "stale",
        "missing_demo",
        "digest",
        "future_build",
    ],
)
def test_rejects_unsafe_tables_and_incomplete_demo(tmp_path: Path, case: str) -> None:
    args, manifest, ids = inputs(tmp_path)
    path = tmp_path / "batch-0"
    data = json.loads(path.read_bytes())
    batch = manifest["batches"][0]
    if case == "invalid_cell":
        data["durations"][0][1] = 0
    elif case == "bad_snap":
        for axis in ("sources", "destinations"):
            data[axis][0]["location"] = [1.8, 1.8]
    elif case == "fallback":
        data["fallback_speed_cells"] = [[0, 1]]
    elif case == "duplicate":
        manifest["batches"][1]["candidates"] = batch["candidates"]
        manifest["batches"][1]["request_points"] = batch["request_points"]
    elif case == "wrong_order":
        batch["candidates"].reverse()
    elif case == "bad_shape":
        data["durations"].pop()
    elif case == "wrong_catalog":
        manifest["catalog_version"] = "wrong"
    elif case == "source":
        manifest["grant"]["provenance"]["origin"] = "original_observation"
    elif case == "permission":
        manifest["grant"]["uses"] = ["planning"]
    elif case == "stale":
        manifest["grant"]["fresh_until"] = NOW.isoformat()
    elif case == "future_build":
        manifest["built_at"] = "2027-01-02T00:00:00Z"
    elif case == "missing_demo":
        start = args.index("--day") + 1
        args[start : start + 2] = [ids[1], ids[0]]
    path.write_bytes(canonical_bytes(data))
    batch["sha256"] = (
        "0" * 64 if case == "digest" else sha256(path.read_bytes()).hexdigest()
    )
    assert run(tmp_path, [*args, "--dry-run"], manifest) == 1
    assert not (tmp_path / "out").exists()
