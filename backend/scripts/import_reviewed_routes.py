"""Validate pinned local OSRM foot tables; never fetch data or run a router."""

import argparse
import json
import math
import os
import sys
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.domain.reviewed_sources import ReviewedUsePolicy, SourceAttribution
from app.providers.reviewed_destinations import (
    REVIEWED_DESTINATIONS,
    ReviewedDestination,
)
from app.providers.reviewed_places import (
    CatalogGrant,
    CatalogReview,
    ReviewedCatalog,
    SourceDigest,
    canonical_bytes,
    load_reviewed_places,
    read_local_file,
)
from app.providers.reviewed_routes import (
    PedestrianBuild,
    ReviewedRoutes,
    ReviewedWalkingLeg,
    RouteKey,
    WalkingTable,
)
from app.schemas.itinerary_proposals import CandidateID
from app.schemas.places import CoordinatesInput, Latitude, Longitude
from app.schemas.reviewed_sources import ReviewedInput, SourceID, SourceVersion


class Batch(ReviewedInput):
    sha256: SourceDigest
    # Both axes must use the same reviewed request order.
    candidates: Annotated[tuple[CandidateID, ...], Field(min_length=2, max_length=100)]
    request_points: tuple[CoordinatesInput, ...]


class RouteReview(ReviewedInput):
    destination_id: SourceID
    catalog_version: SourceVersion
    catalog_sha256: SourceDigest
    engine: Literal["osrm"]
    engine_version: SourceVersion
    profile: Literal["foot"]
    profile_version: SourceVersion
    extract_sha256: SourceDigest
    built_at: AwareDatetime
    max_snap_meters: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    grant: CatalogGrant
    batches: Annotated[tuple[Batch, ...], Field(min_length=1, max_length=32)]
    approved_sha256: SourceDigest | None = None


class Waypoint(BaseModel, strict=True):
    # OSRM also returns names and opaque hints. Never copy them into Roam.
    location: tuple[Longitude, Latitude]
    distance: Annotated[float, Field(ge=0, allow_inf_nan=False)]

    def coordinates(self) -> CoordinatesInput:
        return CoordinatesInput(longitude=self.location[0], latitude=self.location[1])

    def offset_meters(self, requested: CoordinatesInput) -> float:
        """Check axis alignment independently; never derive travel time from this."""
        lon, lat = map(math.radians, self.location)
        start = math.radians(requested.latitude)
        h = (
            math.sin((lat - start) / 2) ** 2
            + math.cos(start)
            * math.cos(lat)
            * math.sin((lon - math.radians(requested.longitude)) / 2) ** 2
        )
        return 12_742_000 * math.asin(math.sqrt(min(1.0, h)))


Seconds = Annotated[float, Field(ge=0, le=604800, allow_inf_nan=False)]


class TableResponse(BaseModel, strict=True):
    code: Literal["Ok"]
    sources: tuple[Waypoint, ...]
    destinations: tuple[Waypoint, ...]
    durations: tuple[tuple[Seconds | None, ...], ...]
    fallback_speed_cells: tuple[tuple[int, int], ...] = ()


def _convert(
    catalog: ReviewedCatalog, review: RouteReview, files: list[Path]
) -> tuple[WalkingTable, dict[str, float]]:
    if (review.destination_id, review.catalog_version, review.catalog_sha256) != (
        catalog.destination_id,
        catalog.catalog_version,
        catalog.source_sha256,
    ):
        raise ValueError("Route review does not match the approved catalog")
    source = review.grant.provenance
    if source.origin != "osm" or review.grant.fields != ("walking_leg",):
        raise ValueError("Expected an OSM walking-leg grant")
    pending = {batch.sha256: batch for batch in review.batches}
    if len(pending) != len(review.batches) or len(files) != len(pending):
        raise ValueError("Expected one file per distinct reviewed batch")
    candidates = {
        place.candidate_id: place.source.coordinates for place in catalog.places
    }
    seen: set[RouteKey] = set()
    legs: list[ReviewedWalkingLeg] = []
    snaps: dict[str, float] = {}
    for path in files:
        data = read_local_file(path)
        batch = pending.pop(sha256(data).hexdigest(), None)
        if batch is None:
            raise ValueError("Unapproved or repeated table")
        ids = batch.candidates
        if (
            len(set(ids)) != len(ids)
            or tuple(candidates.get(key) for key in ids) != batch.request_points
        ):
            raise ValueError("Unapproved batch or invalid candidate references")
        response = TableResponse.model_validate_json(data)
        n = len(ids)
        if (
            response.fallback_speed_cells
            or len(response.sources) != n
            or response.sources != response.destinations
            or len(response.durations) != n
            or any(len(row) != n for row in response.durations)
        ):
            raise ValueError("Fallback or inconsistent square OSRM table")
        for i, origin in enumerate(ids):
            point = response.sources[i]
            snaps[origin] = max(
                snaps.get(origin, 0.0),
                point.distance,
                point.offset_meters(candidates[origin]),
            )
            for j, target in enumerate(ids):
                if i == j:
                    continue
                key: RouteKey = origin, target, "walking"
                if key in seen:
                    raise ValueError("Overlapping directed cells across batches")
                seen.add(key)
                duration = response.durations[i][j]
                if duration is None:
                    continue  # Disconnected: leave absent, never mirror or interpolate.
                build = PedestrianBuild(
                    extract_sha256=review.extract_sha256,
                    extract_at=source.observed_at,
                    built_at=review.built_at,
                    engine=review.engine,
                    engine_version=review.engine_version,
                    profile=review.profile,
                    profile_version=review.profile_version,
                    origin_snap=point.coordinates(),
                    destination_snap=response.destinations[j].coordinates(),
                    fallback=False,
                )
                legs.append(
                    ReviewedWalkingLeg(
                        origin_id=origin,
                        destination_id=target,
                        travel_mode="walking",
                        duration_seconds=math.ceil(duration),
                        classification="engine_estimate",
                        provenance=source,
                        build=build,
                    )
                )
    table = WalkingTable(
        schema_version="1",
        destination_id=catalog.destination_id,
        catalog_version=catalog.catalog_version,
        catalog_sha256=catalog.source_sha256,
        legs=tuple(sorted(legs, key=lambda leg: leg.key)),
    )
    return table, snaps


def _report(
    catalog: ReviewedCatalog,
    table: WalkingTable,
    routes: ReviewedRoutes,
    now: datetime,
    days: list[list[str]],
) -> dict[str, object]:
    ids = {place.candidate_id for place in catalog.places}
    possible = len(ids) * (len(ids) - 1)
    coverage = routes.coverage((leg.key for leg in table.legs), as_of=now)
    outgoing = Counter(key[0] for key in coverage.available)
    incoming = Counter(key[1] for key in coverage.available)
    available = len(coverage.available)
    seconds = sorted(
        (leg.duration_seconds, leg.origin_id, leg.destination_id)
        for leg in table.legs
        if leg.key in coverage.available
    )
    report: dict[str, object] = {
        "candidates": len(ids),
        "possible": possible,
        "available": available,
        "missing": possible - len(coverage.requested),
        "stale": len(coverage.stale),
        "invalid": len(coverage.invalid),
        "coverage_percent": 100 * available / possible if possible else None,
        "no_inbound": sorted(ids - incoming.keys()),
        "no_outbound": sorted(ids - outgoing.keys()),
        "shortest_seconds_from_to": seconds[:5],
        "longest_seconds_from_to": seconds[-5:],
    }
    if days:
        stops = [stop for day in days for stop in day]
        if (
            len(days) != 3
            or any(not 2 <= len(day) <= 4 for day in days)
            or len(set(stops)) != len(stops)
            or not ids.issuperset(stops)
        ):
            raise ValueError("Expected three days of 2-4 distinct catalog stops")
        demo = routes.coverage(
            ((a, b, "walking") for day in days for a, b in pairwise(day)), as_of=now
        )
        report["demo_required"] = len(demo.requested)
        report["demo_unavailable"] = sorted(demo.requested - demo.available)
    return report


def main(
    argv: list[str] | None = None,
    *,
    destinations: tuple[ReviewedDestination, ...] = REVIEWED_DESTINATIONS,
    as_of: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "catalog-review", "route-review", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--table", action="append", type=Path, required=True)
    parser.add_argument("--day", action="append", nargs="+", default=[])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    now = as_of or datetime.now(UTC)
    try:
        review = RouteReview.model_validate_json(read_local_file(args.route_review))
        (destination,) = (
            d for d in destinations if d.destination_id == review.destination_id
        )
        catalog = load_reviewed_places(
            args.catalog,
            destination,
            review=CatalogReview.model_validate_json(
                read_local_file(args.catalog_review)
            ),
            as_of=now,
        )
        table, snaps = _convert(catalog, review, args.table)
        grant = review.grant
        policy = ReviewedUsePolicy(
            grant.provenance.to_domain(),
            "walking_leg",
            SourceAttribution(grant.credit, grant.license_reference),
            grant.uses,
            grant.fresh_until,
        )
        data = canonical_bytes(table.model_dump(mode="json")) + b"\n"
        digest = sha256(data).hexdigest()
        # Dry runs validate a temporary file with M6A, never a runtime artifact.
        with TemporaryDirectory(dir=args.output.parent) as directory:
            staged = Path(directory) / "routes.json"
            staged.write_bytes(data)
            routes = ReviewedRoutes(
                staged,
                catalog,
                approved_sha256=digest,
                policies={policy.provenance: policy},
            )
            report = _report(catalog, table, routes, now, args.day)
            sampled = sum(
                len(b.candidates) * (len(b.candidates) - 1) for b in review.batches
            )
            report.update(
                sha256=digest,
                disconnected=sampled - len(table.legs),
                unsampled=len(catalog.places) * (len(catalog.places) - 1) - sampled,
                max_snap_meters_by_id=snaps,
                excessive_snaps=sorted(
                    key
                    for key, distance in snaps.items()
                    if distance > review.max_snap_meters
                ),
            )
            print(json.dumps(report, sort_keys=True))
            if (
                not report["available"]
                or report["invalid"]
                or report["stale"]
                or report["excessive_snaps"]
                or report.get("demo_unavailable")
            ):
                return 1
            if not args.dry_run:
                if digest != review.approved_sha256:
                    raise ValueError("Publication requires independent output approval")
                os.link(staged, args.output)
    except (ValueError, OSError, OverflowError):
        print(
            "Route import failed: check files, approvals, table shape and output path.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
