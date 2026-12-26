# Offline reviewed-place import

PR #19 M4A. The importer and loader make no network requests. Chicago's
identity is registered, but no Chicago boundary, review file or catalog is
approved yet. Do not substitute fixture data for Chicago.

## Inputs

Prepare UTF-8 JSONL with one allowlisted place object per nonblank line. Project
a locally acquired structured Wikidata subset or independently reviewed
observations into this format; do not supply raw dumps or vendor responses.
For example, this **synthetic test row** is not eligible for a production catalog:

```json
{"destination_id":"fictional-borough","name":" Fictional   Museum ","source_category":"fixture-museum","coordinates":{"latitude":1.5,"longitude":1.5},"provenance":{"origin":"original_observation","source_id":"test-fixture","entity_id":"fixture-01","version":"1","observed_at":"2026-12-24T15:00:00Z"}}
```

A normalized entry has the name `Fictional Museum`, category `museum`,
interests `["culture"]`, ID `c_2943db095b0bafe7b6593b90` derived from the
namespaced identity, and null cost, hours and suggested duration. The source coordinates
and dated provenance are preserved. Optional `cost` uses the reviewed USD
minor-unit contract; confirmed zero is not unknown. Optional `hours` has its
own provenance and known date-specific windows (an empty window list means
closed on that date). Omit dates with unknown hours. A `visit_duration`
requires dated application-estimate provenance and minutes, not a sourced fact.

Maintain a **separately trusted** admin review JSON, never supplied by the source
or bundled as self-authorizing catalog metadata. Its fields are:

- `destination_id`, `registry_version`, `catalog_version`, `mapping_version`.
- `categories`: source type IDs mapped to a Roam `category` and `interests`.
- `source_sha256`: output of `source_fingerprint` in
  [reviewed_places.py](../../backend/app/providers/reviewed_places.py) on the
  reviewed tuple of parsed `PlaceSourceRecord` rows. It hashes sorted, distinct,
  canonical JSON rows separated by LF (no final LF). Review values and their
  origins before pinning the digest; the checksum does not establish rights.
- `grants`: objects with exact `provenance`, `fields`, `uses`, `fresh_until`,
  `credit`, `license_reference`, and HTTPS `source_url`. Coverage needs a
  `coordinates/planning` grant. Each included place field needs both
  `planning` and `persist`; base fields are `label`, `category`, `locality`
  and `coordinates`. Optional facts need their own clearance. Inference
  and export are separate permissions and are neither used nor inferred here.

## Run and review

From the backend, once those inputs are ready:

```bash
uv run --offline --no-sync --frozen python -m scripts.import_reviewed_places --destination chicago-us-il --input chicago-reviewed.jsonl --review chicago-review-v1.json --version chicago-v1 --output chicago-v1.json --dry-run
```

Use `--previous` to report added, removed and changed candidate counts against
a prior snapshot. Review the JSON summary, then remove `--dry-run` to create a
new file. Imports are all-or-nothing. Exact normalized duplicates collapse and
are counted separately. Conflicting source IDs, stable candidate ID collisions,
and same-name records in the same four-decimal coordinate bucket are rejected
for review, not merged. The spatial heuristic does not replace human review.
Output paths must be new and on a filesystem supporting same-directory hard
links. Input and output are bounded; dry runs do not write even temporary files.

The runtime loader takes the catalog, registered destination, separately
trusted review and current time. It checks the schema, destination/version,
source digest, category projection, coverage and active grants; freshness
is checked without adding build-clock fields to the artifact. Loaded places
are local planning values, not a display, export or model-input projection.

## M4B prerequisites

1. Approve a bounded Chicago planning area, recording real coordinates, source
   revision, observation/verification time, attribution and a fresh coverage
   grant. Add it to the [registry](../../backend/app/providers/reviewed_destinations.py).
2. Separately authorize acquisition of a bounded local export of permitted
   structured facts (for example reviewed Wikidata QIDs, names, coordinates,
   classes and locality), or permitted first-hand observations. Check their
   origin and rights under the [project policy](../provider-rights.md); no
   Google-derived data, copied prose, media or restricted data. Separately
   source any known hours or costs, or leave them unknown.
3. Review locality, point accuracy, duplicates, categories and usable pilot
   coverage; pin source revision, projection and mapping. Establish explicit
   per-field rights, notices and freshness deadlines. Dry-run, review the
   summary and any diffs, publish a new immutable version, and verify reload
   offline. Routing evidence remains a separate milestone.

For another destination, add a reviewed registry record and its own reviewed
input and manifest, then use its ID with the same command and loader.
