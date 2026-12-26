"""Build an immutable reviewed-place snapshot from a local JSONL export."""

import argparse
import json
import os
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app.domain.reviewed_sources import SourceIdentity
from app.providers.reviewed_destinations import (
    REVIEWED_DESTINATIONS,
    ReviewedDestination,
)
from app.providers.reviewed_places import (
    MAX_FILE_BYTES,
    MAX_PLACES,
    CatalogReview,
    CatalogValidation,
    PlaceSourceRecord,
    ReviewedCatalog,
    ReviewedCatalogError,
    ReviewedPlace,
    canonical_bytes,
    read_local_file,
    source_fingerprint,
)
from app.services.destination_resolution import DestinationResolutionError


@dataclass
class ImportSummary:
    processed: int = 0
    accepted: int = 0
    rejected: int = 0
    exact_duplicates: int = 0
    conflicting_records: int = 0
    category_distribution: dict[str, int] = field(default_factory=dict)
    unknown_cost: int = 0
    unknown_availability: int = 0
    source_sha256: str | None = None
    failures: list[str] = field(default_factory=list)
    changes: dict[str, int] | None = None


def _unique_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _parse_records(
    data: bytes,
    summary: ImportSummary,
) -> list[tuple[int, PlaceSourceRecord]]:
    records: list[tuple[int, PlaceSourceRecord]] = []
    for line, text in enumerate(data.decode("utf-8").split("\n"), 1):
        if not text.strip():
            continue
        summary.processed += 1
        if summary.processed > MAX_PLACES:
            raise ReviewedCatalogError("Input exceeds the place record limit")
        try:
            json.loads(text, object_pairs_hook=_unique_json_keys)
            records.append((line, PlaceSourceRecord.model_validate_json(text)))
        except ValidationError as exc:
            summary.rejected += 1
            kinds = ", ".join(sorted({error["type"] for error in exc.errors()}))
            summary.failures.append(f"Line {line}: invalid source record ({kinds})")
        except (ValueError, RecursionError):
            summary.rejected += 1
            summary.failures.append(f"Line {line}: invalid source record")
    summary.source_sha256 = source_fingerprint(tuple(row for _, row in records))
    return records


def _normalize(
    records: list[tuple[int, PlaceSourceRecord]],
    validator: CatalogValidation,
    summary: ImportSummary,
) -> tuple[ReviewedPlace, ...]:
    identities: dict[SourceIdentity, list[tuple[int, PlaceSourceRecord]]] = defaultdict(
        list
    )
    for line, row in records:
        identities[row.identity].append((line, row))

    valid: list[tuple[int, ReviewedPlace]] = []
    for group in identities.values():
        line, first = group[0]
        if any(row != first for _, row in group):
            summary.rejected += len(group)
            summary.conflicting_records += len(group)
            summary.failures.append(
                f"Line {line}: conflicting records for source identity"
            )
            continue
        summary.exact_duplicates += len(group) - 1
        try:
            valid.append((line, validator.normalize(first)))
        except (ReviewedCatalogError, PermissionError) as exc:
            summary.rejected += 1
            summary.failures.append(f"Line {line}: {exc}")

    ids = Counter(place.candidate_id for _, place in valid)
    locations = Counter(place.source.possible_duplicate_key for _, place in valid)
    places: list[ReviewedPlace] = []
    for line, place in valid:
        if (
            ids[place.candidate_id] > 1
            or locations[place.source.possible_duplicate_key] > 1
        ):
            summary.rejected += 1
            summary.conflicting_records += 1
            summary.failures.append(
                f"Line {line}: candidate collision or possible duplicate"
            )
        else:
            places.append(place)

    summary.accepted = len(places)
    summary.category_distribution = dict(Counter(place.category for place in places))
    summary.unknown_cost = sum(
        place.source.cost is None or place.source.cost.certainty == "unknown"
        for place in places
    )
    summary.unknown_availability = sum(place.source.hours is None for place in places)
    return tuple(places)


def _write_new_catalog(path: Path, catalog: ReviewedCatalog) -> None:
    data = canonical_bytes(catalog.model_dump(mode="json")) + b"\n"
    if len(data) > MAX_FILE_BYTES:
        raise ReviewedCatalogError("Output exceeds the catalog size limit")
    # A same-directory hard link publishes the finished file atomically without
    # replacing an existing path, including one created after validation.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        temporary.write_bytes(data)
        os.link(temporary, path)
    finally:
        temporary.unlink()


def _prior_changes(
    previous: ReviewedCatalog, current: ReviewedCatalog
) -> dict[str, int]:
    if previous.destination_id != current.destination_id:
        raise ReviewedCatalogError("Prior catalog is for a different destination")
    if previous.catalog_version == current.catalog_version:
        raise ReviewedCatalogError("Use a new version when replacing a catalog")
    old = {place.candidate_id: place for place in previous.places}
    new = {place.candidate_id: place for place in current.places}
    return {
        "added": len(new.keys() - old.keys()),
        "removed": len(old.keys() - new.keys()),
        "changed": sum(old[key] != new[key] for key in old.keys() & new.keys()),
    }


def main(
    argv: list[str] | None = None,
    *,
    destinations: tuple[ReviewedDestination, ...] = REVIEWED_DESTINATIONS,
    as_of: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--review", type=Path, required=True, help="Trusted local review"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--dry-run", "--validate-only", action="store_true")
    args = parser.parse_args(argv)
    summary = ImportSummary()

    try:
        matches = [d for d in destinations if d.destination_id == args.destination]
        if len(matches) != 1:
            raise ReviewedCatalogError("Destination is unsupported or not unique")
        review = CatalogReview.model_validate_json(read_local_file(args.review))
        if args.version != review.catalog_version:
            raise ReviewedCatalogError(
                "Requested version does not match trusted review"
            )
        validator = CatalogValidation.prepare(
            matches[0], review, as_of or datetime.now(UTC)
        )
        records = _parse_records(read_local_file(args.input), summary)
        places = _normalize(records, validator, summary)
        if not places and not summary.failures:
            raise ReviewedCatalogError("No place records were supplied")
        if not summary.failures:
            catalog = validator.assemble(places)
            if args.previous is not None:
                previous = ReviewedCatalog.model_validate_json(
                    read_local_file(args.previous)
                )
                summary.changes = _prior_changes(previous, catalog)
            if not args.dry_run:
                _write_new_catalog(args.output, catalog)
    except FileExistsError:
        summary.failures.append("Output already exists; no catalog was overwritten")
    except (OSError, UnicodeError, ValidationError):
        summary.failures.append("Could not read, validate or publish the local files")
    except (ReviewedCatalogError, DestinationResolutionError) as exc:
        summary.failures.append(str(exc))
    except ValueError:
        summary.failures.append("Invalid trusted review or freshness configuration")
    print(json.dumps(asdict(summary), sort_keys=True))
    return int(bool(summary.failures))


if __name__ == "__main__":
    raise SystemExit(main())
