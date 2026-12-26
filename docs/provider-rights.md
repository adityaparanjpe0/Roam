# PR #19 source permissions and release gates

2026-12-24 · Engineering decisions, not a legal opinion. Builds on the
[PR #18 review](pr18-final-review.md), [Places](adr/0017-google-places-discovery.md),
[Routes](adr/0018-routing-foundation.md), [proposals](adr/0019-structured-itinerary-proposals.md)
and [orchestration](adr/0022-itinerary-orchestration.md) decisions.
Unknown permission means exclude the field, not assume consent.

| Source | Permitted or proposed use | Roam boundary |
|---|---|---|
| [Wikidata structured facts](https://www.wikidata.org/wiki/Wikidata:Licensing) | CC0 main-namespace facts: reviewed QIDs, labels, categories, locality and coordinates may be normalized, ranked, retained and displayed. Credit source and revision for traceability. | Send only necessary cleared fields to Groq. No linked prose, photos, copied vendor data or unreviewed imports. Future PDF only from export-cleared fields. |
| Original observations | Team-owned or explicitly licensed durations, hours and prices with dates, method and scope. | Record contributor permission for each use. Keep route evidence local. Missing or stale facts are not verified. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | ODbL allows adaptation under conditions. Proposed local walking calculation and separate directed artifact; no OSM data to the model. | Conditional on the gate below. No public Nominatim harvesting or public router dependency. |
| [GraphHopper pricing](https://www.graphhopper.com/pricing/) and [terms](https://www.graphhopper.com/terms/) | Free plan: non-commercial, 500 credits/day, limited profiles, no card required; GraphHopper and applicable data attribution. | Not selected. Confirm foot access, eligible use, precomputation, durable storage and redistribution before considering it. Credits are not guaranteed requests. |
| Google Places and Routes | Preserve standalone integrations only. Standard non-EEA terms permit attributed display without a map, not ordinary use with a non-Google map. Place IDs may be stored indefinitely; respective lat/lng caches up to 30 consecutive days. | No Google-derived planner inputs, including IDs, names, addresses, coordinates, ratings, hours, prices, travel times or rankings. No planner caching, inference, replay, saved schedules or PDF from these. ID substitution, transient processing and non-training inference do not establish clearance. |
| Groq / GPT-OSS | Only authorized, minimized preferences and cleared candidate facts for one structured proposal. Validate IDs and times before retaining permitted results. | No raw responses, reasoning, prompts, credentials, user identifiers or unrestricted free text in storage/logs. Model rights do not cure upstream restrictions. |

**OSM gate before distribution or pilot use.** Credit © OpenStreetMap
contributors with the [license link](https://www.openstreetmap.org/copyright)
in routing UI, preview and saved view; retain notices in any future cleared
export. Review the extract, processed graph, leg table and saved outputs
separately under [ODbL §§4.2–4.6](https://opendatacommons.org/licenses/odbl/1-0/)
and [OSMF routing guidance](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines).
Treat the reusable leg table conservatively as a possible derivative database.
For applicable public use, meet share-alike and offer machine-readable
derivative data or qualifying alterations/method and additional contents.
Document classification, notices and delivery method before committing data
to a public repository. Separation aids compliance; it does not exempt data.
Never include private trips in a public data offer. If obligations cannot be
met, exclude the artifact. OSRM's [software license](https://github.com/Project-OSRM/osrm-backend)
does not relicense OSM. No PDF implementation in this PR.

**Google gate.** Recheck applicable billing jurisdiction and agreement.
[General terms §3.2.3](https://cloud.google.com/maps-platform/terms),
[specific terms §§10, 15, 20](https://cloud.google.com/maps-platform/terms/maps-service-terms),
[Places](https://developers.google.com/maps/documentation/places/web-service/policies)
and [Routes](https://developers.google.com/maps/documentation/routes/policies)
do not establish the full editable, durable workflow. Agent Tools have a
separate limited exception. This exclusion is Roam policy, not a claim that
all inference is categorically forbidden.

**Retention and access.** For each field record source/version, observation
and refresh dates, license, transformation, AI, display, retention, attribution
and export permissions. Require trip-lifetime rights for preview/replay and
canonical fields; otherwise omit or reject before generation. Preserve historical
snapshots and warnings; flag stale/removed places without silent substitution.
Freshness for new planning is separate from permission to retain old results.

**$0 gate.** No hosted geographic calls. Before a separately approved live
smoke verify free-only account status, [model limits](https://console.groq.com/docs/rate-limits),
[input rights](https://console.groq.com/docs/legal/services-agreement) and
[retention controls](https://console.groq.com/docs/your-data) (possible
monitoring logs up to 30 days, longer if legally required). No billing
activation. Keep one attempt, no retry, one in flight, two/minute, ten/UTC
day and 8,000 reserved units/minute or stricter account limits. Charge failed
dispatches; enforce owner admission, an overall deadline and CI denial.
Log only safe counts, timings, outcome and usage. Process guards and alerts
are not account-wide caps. If access is uncertain, stay offline.
