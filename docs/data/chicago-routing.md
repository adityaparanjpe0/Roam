# Chicago walking evidence — M6B blocked, 2026-12-24

The [Chicago catalog](chicago-provenance.md) is still absent. Zero approved
candidates imply zero possible directed non-self pairs. No table was acquired
or published: valid, missing, invalid and stale counts over the empty set are
all zero; percentage, isolated venues, supported clusters and real three-day
coverage are **not measurable**. No acquisition date, source release or
approved digest exists. No geographic requests or downloads ($0). OSRM and
Osmium were not found on PATH. No installation or download was attempted.

## Before real use

1. Finish M4B. Approve Chicago bounds, catalog version, candidate IDs, actual
   pedestrian access points and fresh planning rights for the coordinates.
   Do not substitute a venue centroid for an unreviewed entrance.
2. Follow [ADR 0023](../adr/0023-real-world-generation.md) and the
   [OSM gate](../provider-rights.md). Obtain separate approval for substantial
   downloads and tools. Pin a dated [Illinois extract](https://download.geofabrik.de/north-america/us/illinois.html)
   and record URL, UTC acquisition time, data timestamp and SHA-256. Retain a
   reviewed buffer around the pilot to avoid cutting paths. Credit
   [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
   Resolve classification of the graph, reusable table and saved results,
   [ODbL §§4.2–4.6](https://opendatacommons.org/licenses/odbl/1-0/) notices,
   share-alike and machine-readable data/alteration offer where applicable.
   No distribution or pilot approval is implied by the importer.
3. Pin OSRM and its foot profile including dependencies. Record the build
   timestamp, options, resource use and input/output checksums. Use the
   [local Table service](https://project-osrm.org/docs/v5.24.0/api/#table-service)
   only, with no fallback speed or duration scaling. Check both directions,
   crossings, stairs, pedestrian access, disconnected paths and snapped
   entrances against independent samples. No Google data or public routers.

## Reproduction with cleared inputs (not executed for Chicago)

Example from a local build directory containing the approved buffered
`pilot.osm.pbf` and pinned OSRM profiles. In a compatible shell:

```sh
osrm-extract -p profiles/foot.lua pilot.osm.pbf
osrm-partition pilot.osrm
osrm-customize pilot.osrm
osrm-routed --algorithm mld --ip 127.0.0.1 --port 5000 pilot.osrm
```

In a second shell, use one ordered list of reviewed longitude,latitude pairs
per cluster (2–100 points, semicolon-separated in `cluster-01.coords`).
Do not repeat directed cells across batches. A separate two-point batch can
cover a cross-cluster link. Retain the exact request and raw local output.

```sh
points=$(cat cluster-01.coords)
curl --fail --max-time 30 --noproxy '*' "http://127.0.0.1:5000/table/v1/foot/$points?annotations=duration" -o cluster-01.json
sha256sum pilot.osm.pbf cluster-01.json
```

From the backend use a separately maintained trusted route review matching
[RouteReview](../../backend/scripts/import_reviewed_routes.py):

- Pin destination_id, catalog_version, catalog_sha256 (catalog source digest),
  engine `osrm`, engine_version, profile `foot`, profile_version, extract_sha256,
  built_at and a locally reviewed positive max_snap_meters. No universal snap
  threshold or freshness interval is assumed.
- For each entry in batches record raw response sha256, ordered candidates
  and matching request_points (latitude/longitude objects). Review the exact
  order against both matrix axes. Use at most 32 batches per artifact.
- Supply a [grant](../runbooks/reviewed-place-import.md) for exactly
  `walking_leg`, origin `osm`, observed_at equal to the extract data timestamp,
  versioned source identity, attribution, license, URL, planning and persist
  rights, and fresh_until. Do not send routes to the model. Rebuilding does
  not reset source age.

With files under the backend and six distinct reviewed IDs assigned to shell
variables A–F, run (repeat `--table` for every reviewed batch):

```sh
uv run --offline --no-sync --frozen python -m scripts.import_reviewed_routes --catalog app/providers/data/chicago_v1.json --catalog-review chicago-review-v1.json --route-review chicago-routes-review-v1.json --table cluster-01.json --output app/providers/data/chicago_routes_v1.json --day "$A" "$B" --day "$C" "$D" --day "$E" "$F" --dry-run
```

The dry run reloads a temporary candidate artifact through M6A; its digest
is **not** approval. Inspect reported shortest and longest legs and snap
offsets; investigate anomalies rather than silently dropping outliers.
Invalid inputs, fallback, duplicate cells, stale evidence, excessive snaps
or an incomplete requested demo block publication. Null cells and unsampled
pairs both remain missing. Report candidates lacking inbound or outbound
connections; this is not proof of graph connectivity. Confirm cluster
coverage separately. Only after review pin approved_sha256 in the trusted
manifest and repeat without `--dry-run` to create a **new** file. Never
overwrite old versions. Rebuild and re-review after input, endpoint, profile,
permission or freshness changes.

## Offline demonstration only

From the backend: `uv run --offline --no-sync --frozen pytest -q tests/test_import_reviewed_routes.py tests/test_reviewed_routes.py tests/test_routing_service.py`.
The fictional fixture has six stops and five available legs of 30 possible
(16.67%); one disconnected, 24 unsampled, none invalid or stale. The three
days use 0→1 (121 s), 2→3 (123 s), 4→5 (125 s). Other legs are 3→2 and 5→4
(170 s each). These are synthetic matrix cells rounded up, not observations
or Chicago estimates. No overnight leg or scheduling buffer is included.
