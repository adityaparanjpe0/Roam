# Chicago pilot catalog: source and review record

**2026-12-24 · PR #19 M4B · Blocked; no published catalog.**
The [registry](../../backend/app/providers/reviewed_destinations.py) recognizes
`chicago-us-il` and `America/Chicago`, but has no approved planning rectangle.
There is no coverage grant, approved candidate manifest or `chicago-v1` artifact.

## Acquisition record

The [bounded SPARQL query](chicago-candidates.rq) was submitted using curl with
the project URL in its User-Agent, a 35-second client time limit, and no
automatic retries. Two attempts: the sandbox could not connect; one approved
out-of-sandbox attempt timed out with zero bytes and no HTTP response. Remote
receipt could not be verified. There is no acquisition timestamp or snapshot.
No further attempts, other provider calls or paid usage.

| Catalog metric | Result |
|---|---|
| Source records acquired | 0 |
| Accepted / rejected | 0 / 0; no production batch reached validation |
| Accepted locations and category distribution | None |
| Unknown cost / opening-hour percentages | Not applicable; no candidates |
| Geographic coverage | Not established |

## Source and fallback export

Use [Wikidata main-namespace structured data](https://www.wikidata.org/wiki/Wikidata:Licensing)
under CC0; credit Wikidata contributors and retain QIDs and statement links.
The query uses [Chicago Q1297](https://www.wikidata.org/wiki/Q1297), the city
point and a six-kilometer search radius, plus administrative locality and type
claims. It returns at most 150 rows with an English label, class and best-rank
coordinate statement. The radius is only a filter, not a boundary, route or
distance guarantee. The locality, sitelink and radius filters can omit good
candidates; multiple rows can describe one venue. Neither sitelinks nor
subclass matches verify access, current operation or visitor relevance.

From the repository root in PowerShell, use a **new** local snapshot path:

```powershell
$chicagoExport = 'tmp/chicago-wdqs.unapproved.json'
if (Test-Path -LiteralPath $chicagoExport) { throw 'Choose a new snapshot path.' }
curl.exe --get --fail --silent --show-error --connect-timeout 10 --max-time 35 --max-filesize 1048576 --user-agent 'RoamCatalog/0.1 (https://github.com/adityaparanjpe0/Roam)' --header 'Accept: application/sparql-results+json' --data-urlencode 'query@docs/data/chicago-candidates.rq' --output $chicagoExport 'https://query.wikidata.org/sparql'
if ($LASTEXITCODE -ne 0) { throw 'No usable export; do not import or immediately retry.' }
[DateTime]::UtcNow.ToString('o')
Get-FileHash -Algorithm SHA256 -LiteralPath $chicagoExport
```

Alternatively, open the [Wikidata Query Service](https://query.wikidata.org/),
paste the query, execute once, and download JSON to the same local path.
Record the actual UTC receipt time, query revision and snapshot SHA-256 only
after a successful export. Follow [WDQS limits](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual#Query_limits)
and the [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy).
Inspect that the JSON contains `results.bindings` before using it; keep the
file unapproved, outside production data. Do not commit failed or partial exports.

## Review, project, and import

1. **Approve the coverage separately.** Record the intended walkable pilot
   rectangle (southwest and northeast), its source and version, verification
   time, license/attribution and expiry. Update the registry and create
   the matching fresh `coordinates/planning` grant. Do not derive approval
   from the city point, the query radius, or the returned extremes.
2. **Review the rows.** Aim for 20–30 coherent locations across at least
   three interest groups. For each QID verify the name, coordinate statement,
   referenced origin, locality, plausible visitor access and useful type.
   Exclude conflicting or restricted data and check for nearby duplicates.
   Keep the exact selected QIDs, coordinate statements, selected types and
   reasons for exclusions alongside the snapshot hash. No reliable food or
   entertainment result is preferable to an unsupported inclusion.
3. **Project one JSONL row per approved QID** into
   `backend/chicago-reviewed.jsonl`. Use `destination_id: "chicago-us-il"`,
   `name` from `name.value`, and `source_category` from the selected
   `type.value` URI's final QID. Parse `coordinate.value` as
   `Point(longitude latitude)` and preserve the numeric values. Use provenance
   `origin: "wikidata"`, `source_id: "wikidata"`, the final QID in
   `place.value` as `entity_id`, a snapshot tag such as
   `wdqs-<first 16 hex of snapshot SHA-256>` as `version`, and the actual
   export receipt time as `observed_at` (not an on-site verification).
   Omit `cost`, `hours` and `visit_duration` unless separately sourced or
   explicitly reviewed as an estimate under the appropriate contract.
4. **Write a separate trusted review** as `backend/chicago-review-v1.json`.
   Use the [manifest instructions](../runbooks/reviewed-place-import.md)
   to pin the normalized source fingerprint, mapping version and exact field
   grants. Record source URLs, license notices and freshness expiry. Map
   source types to project categories and interests as application
   classifications, not Wikidata facts. No client or row grants rights.
5. From the backend, run the dry run below. Review counts/reasons, QIDs,
   coordinate ranges, coverage concentration, diversity and unknown counts;
   publish only after approval by removing `--dry-run`. Reload offline with
   the same destination and manifest, then import the pinned snapshot to a
   different new path and compare bytes. For refresh, repeat source review,
   use a new version and compare via `--previous`; don't replace accepted
   historical data or reuse expired grants.

```powershell
uv run --offline --no-sync --frozen python -m scripts.import_reviewed_places --destination chicago-us-il --input chicago-reviewed.jsonl --review chicago-review-v1.json --version chicago-v1 --output app/providers/data/chicago_v1.json --dry-run
```

Create the output directory before publishing if needed. The checked-in
offline tests exercise both import modes against the current Chicago registry;
neither can promote synthetic fixture coverage into production.
