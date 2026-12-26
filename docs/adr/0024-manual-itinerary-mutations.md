# ADR 0024 — Versioned manual itinerary mutations

2026-12-26 · PR #20 M1 · Approved by the developer with the refinements below.
Only request and acknowledgement-detail schemas are implemented in M1.
Persistence, routing and UI are later checkpoints.

## Contract and transaction

Use one `PATCH /api/v1/trips/{trip_id}/itinerary` with a session, existing
trusted-origin and CSRF checks, and one UUID `Idempotency-Key` header.
The [request schema](../../backend/app/schemas/itinerary_mutations.py) requires
a positive `base_version` and exactly one operation:

| Operation type | Fields besides the discriminator |
|---|---|
| `add_activity` | Required title, category, date, start_time and end_time; optional nullable location_label and cost |
| `edit_activity` | Activity UUID and nonempty changes: title, category, nullable location_label or nullable cost |
| `move_activity` | Activity UUID, target date and both local times |
| `remove_activity` | Activity UUID and optional strict boolean confirm_empty_itinerary |
| `set_activity_lock` | Activity UUID and required strict boolean locked |

Dates are YYYY-MM-DD, times are local HH:MM on one date, and a non-null
cost supplies integer minor units and per_person/group basis in trip currency.
On edit, omission preserves the field and explicit null clears location or
cost, not title or category. A move changes chronological position; the
server derives order. Unknown fields, including client-supplied source and
validation metadata, are rejected. Notes are not writable in this PR.
Trip dates, timezone/DST resolution, applicability, version and authorization
are service checks, not properties proven by request parsing.

Under the owned parent-row lock, look up successful receipts before rejecting
a stale version. Scope receipts by owner, trip and operation and compare a
canonical hash of the whole request (including confirmation/acknowledgement).
Identical retries return the applied version and the current canonical
itinerary, flagged as replayed; a changed request needs a new key. Rejected
requests do not create success receipts. Avoid a second copy of the schedule
in the edit receipt. Apply one command to a copy, check locks, project evidence,
validate, then atomically store affected rows, metadata, the next version and
receipt. Do not move unrelated activities, run repair, or call providers.
No-op writes do not advance versions. Use owner-scoped 404s, 409 for version,
lock and idempotency conflicts, and 422 for invalid commands or infeasibility.
Accepted generator references remain historical. The mixed saved read model
and success envelope are M3 contracts, not additions to generated acceptance.
Existing claim/version fences invalidate previews across manual writes.

An owner must issue a separate unlock before editing or removing a locked
stop. Lock title, category, date/times, location, cost, notes and activity
provenance. Derived ordering, legs and reports may change around it without
changing the commitment. Continue to block whole-trip deletion or itinerary
replacement under the existing lock protections. Removing the final stop
requires explicit confirmation under the version check; retain a persisted
empty itinerary distinct from a trip that never had one.

## Evidence and acknowledgement

Retain authorized, still-applicable evidence on unaffected fields. Invalidate
a leg when its directed endpoints, mode or applicable timing changes; do not
reattach a duration solely because the destination stop survived. Do not
carry an earlier hours verdict to a new interval without applicable windows.
Missing legs are unknown, never zero. Validate against every still-applicable
known constraint before allowing acknowledgement. An unrelated edit cannot
turn a known violation into an acknowledgeable unknown. Known closure,
insufficient known travel gap, overlap and applicable budget overruns block.
Manual edits never trigger schedule repair.

Only newly introduced or worsened unknown/stale travel or hours findings
require explicit acknowledgement on manual writes. Unknown costs are visible,
excluded from known totals and do not establish affordability. An
`ACKNOWLEDGEMENT_REQUIRED` 409 carries typed details with the base version,
the relevant findings and a lowercase 64-hex server-derived token. Keep the
standard error envelope and add a typed detail variant at M10; do not
change the shape of existing errors or encode findings into a JSON string.
Finding activity IDs refer to saved stops; a marker identifies a not-yet-saved
addition without minting a placeholder activity ID.

Bind the token to owner, trip, base version, canonical command (including
final-removal confirmation), and the exact recomputed evidence findings.
Use the existing canonical request hashing approach for a confirmation
fingerprint; it is not authentication or authority to skip validation.
Recompute and compare under the parent lock before writing. Changed findings,
command or base version require fresh review; stale versions still conflict.
Resubmitting with a token uses a new idempotency key. Generated-preview
acceptance continues to require applicable reviewed walking evidence and never
uses this manual exception.

## Cost provenance and storage follow-up

An identity-bearing replacement converts the stop to user-entered, retaining
its activity UUID but dropping the active candidate binding and invalidated
facts. The historical generation is not rewritten. A cost-only change does
**not** replace the activity identity. The preferred narrow migration is to
allow the existing `cost_confidence=user` on known costs in edited schedules
regardless of activity origin. Update the amount/basis/mark together; explicit
clearing stores unknown, not an old provider amount. Keep valid geographic,
opening-hours and route evidence. Display user-supplied as distinct from
provider-confirmed; pass the known value into the applicable budget subtotal
without changing its display provenance. Generated responses and generated
persistence must still reject user overrides.

M2 must prove the SQL/model change can preserve legacy rows, enforce amount
and basis combinations, and support a guarded downgrade. M3/M6 must prove
that stored/read validation can keep unrelated evidence and distinguish an
override from a provider fact. If that cannot be done cleanly, reject the
provider-cost-only operation at the later service boundary and document its
deferral rather than downgrading trusted facts. No generic field-provenance
store, provider calls, new dependencies or Geoapify/AI replan integration.
