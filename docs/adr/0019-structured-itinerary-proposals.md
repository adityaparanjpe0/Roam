# ADR 0019: Shared itinerary proposals before provider integration

- Date: 2026-12-07
- Status: Milestones 1–4 human-committed; M5 offline evaluation local review, live approval pending
- Owner: user with Codex assistance

2026-12-14 assignment update: [ADR 0020](0020-deterministic-feasibility-engine.md)
records PR #16's synthetic-only feasibility boundary. PR #17 now owns unified
Docker configuration; PR #18 owns orchestration and the rights gate below.
This supersedes the earlier PR numbering without relaxing source restrictions.

## Milestone 5: reusable evaluation and smoke gates

Final smoke update: separately approved remaining two prompt-v2 cases both passed,
exactly two calls with one 61-second pause and no retry. Food/culture: 724 input,
142 completion, 866 total, reasoning subset 47, 751.63 ms. Unknown-information:
683/85/768, reasoning 27, 553.83 ms. All parse/schema/reference/date/acceptance
checks passed. Together with the earlier v2 single-case success, all three small
synthetic scenarios are verified; v1's two failures remain historical evidence.
No feasibility, comprehensive quality, real-data rights or billing-dashboard
claim. See runbook for proposals and final limitations. No more calls authorized.

Latest live evidence: separately approved prompt-v2 retest accepted one synthetic
proposal (2027-03-01, c_00000000, 10:00–11:30), no retries. All acceptance stages
passed. Actual tokens 683+93=776, reasoning subset 35, latency 677.26 ms.
Mock/false preserved. This resolves the observed time-format failure for this
case, not comprehensive generation quality/feasibility or real-data rights.
Original multi-day smoke cases and account-side billing evidence remain pending.

Prompt fix update: current behavioral version is itinerary-proposal-v2, with a
clear distinction between proposed times and unknown factual data, explicit
HH:MM choices and a valid shape example. Time-field descriptions now survive
the provider projection; shared field shapes/local correctness remain unchanged.
Groq docs demonstrate description metadata but regex/format enforcement was not
explicitly established for the selected strict subset, so none is assumed.
Single-case reservation is 7303; other smoke cases 7524 and 7303, all below the
reference proxy (not actual usage). v1 remains historical. v2 live test is pending
new single-request approval; no request/model switch/retry is authorized here.

Focused debugging update: valid JSON dates/times reproduce identically under
Python- and JSON-mode Pydantic validation. No global strict mode/date parsing bug
or provider strict-mode toggle bug confirmed. Provider schema deliberately lacks
some local constraints; full mocked envelopes prove both valid acceptance and
shape-valid/local-invalid rejection. Actual failed live content remains lost.
Safe bounded location/type diagnostics now survive rejection; synthetic-only
single-request opt-in can show redacted normalized JSON without header/prompt/
reasoning data. No schema or candidate check weakened. One future diagnostic
request is prepared, not authorized/executed; see runbook for exact command.

Approved live smoke update (2026-12-07): human confirmed Free access and allowed
up to three calls. One real sightseeing call returned parseable content and
536 prompt / 151 completion / 687 total tokens, including 97 reasoning tokens,
in 604.35 ms. Local proposal validation rejected INVALID_SCHEMA. The runner
stopped, no retries, two cases not run and no between-case wait reached. No
accepted proposal exists to display. Rejected output was not retained; the exact
field/root cause is unverified. This proves provider authentication/envelope/
usage retrieval, not successful itinerary generation or model quality. No Google
content sent; mock defaults preserved. Test admin URL is absent, so isolated
PostgreSQL tests could not run. Further live attempts require renewed approval
after diagnostics. Account-side charge evidence remains manual. This update
supersedes earlier statements that no PR #15 live call had ever occurred.

M4 is committed as c98c833. scripts.evaluate_itinerary_proposals evaluates eight
synthetic cases offline; a separately approved live path uses only three small
cases, one request each, pacing 61 seconds between cases. No retry/repair and
stop on first live failure. CI rejects live mode, acknowledgment flags and a
temporary explicit approval environment are required, account tier still needs
human verification. .env ignore/untracked status was verified, no values printed.

Report stage validity, reference accuracy, usage when available (even after a
returned response is rejected), latency, safe failures and all started-case
denominators. No raw prompts, itinerary output, reasoning text or keys. Missing
usage is null, no calls are made to count tokens, and live billing remains manual.
Not-run cases are explicit. Default fake results are not model-quality evidence.
See the [runbook](../runbooks/itinerary-proposals.md) for exact commands, metrics
and limits. No actual live requests are authorized/executed by M5 implementation.

## Milestone 4: internal proposal acceptance and admission

Milestone 3 is human-committed as 2883cfb. generate_proposal revalidates the shared
context, prepares the versioned envelope, and defaults to fake output through
the normal offline-only settings loader. Fake output goes through the same
accept_proposal checks as live content. The result retains feasibility=not_checked.
No shared PR #16 schema changes, endpoint, DB connection or persistence added.

Live service use requires an explicit validated development GroqAccess; normal
environment activation remains offline-only. CI/GITHUB_ACTIONS rejects live use.
The optional provider injection seam is for offline tests and cannot be used
without explicit access. One structural protocol describes generate(prepared).
No alternate model/provider fallback or tool execution. Account tier/permission
is not inferred from a key or approval flag. No actual live call was authorized.

Acceptance layers: strict bounded JSON (including duplicate-key/nonstandard
number rejection), shared Pydantic schema, exact requested dates in order, then
allowlisted and globally unique candidate references. Error messages contain
only stable codes, not rejected content. Membership/duplicate checks are expected
O(C+A). Overlap, travel time, budget/hours and DST feasibility stay with PR #16;
an accepted proposal can still fail those checks. Persisted activity UUIDs belong
to future authorized persistence, not model output or this unvalidated proposal.

The process-wide GenerationGuard admits one live request at a time, fail-fast;
no waiting queue. Reserve the conservative input/completion/framing proxy before
dispatch. At most two attempts and 8,000 reserved units per fixed 60-second
window, ten attempts per UTC day, with no refund on failure/smaller actual usage.
The daily ceiling therefore reserves at most 80,000 proxy units; no second daily
token ledger is needed. State is fixed-size, thread-safe and clock-injectable.
Busy/capacity/quota rejects never call the provider. Context managers release
the in-flight gate on provider or proposal failure. No retries or repairs.

The budget is pessimistic, not actual tokenization or account-side quota proof.
Large contexts exceeding that proxy can still produce offline proposals, while
live admission fails without truncation or upgrade. Actual successful usage is
returned separately; missing usage remains unknown. Errors before a successful
outcome may leave actual usage unknown, not zero. Reasoning is included in the
completion cap and is never added twice. Restarts/multiple workers reset state;
only an unupgraded Free account is the financial boundary. No dollar-cap claim.

GenerationOutcome contains result, prompt version, actual adapter attempt count
(zero for fake), optional usage and optional reasoning-token count; repr hides
content. There is no HTTP error envelope until a public endpoint is designed in
PR #18. All mocked outputs are software tests, not model-quality measurements.

## Milestone 3: Groq transport adapter

Milestone 2 is human-committed as 4f6caf0. GroqLlmProvider uses explicit validated
development GroqAccess (approved plus a secret key), with the allowlisted
generation settings. The normal environment loader remains offline-only; there
is no factory, service, endpoint or live activation yet. Explicit configuration
objects are not proof of account tier or permission. No live calls were made.

One fixed-host POST uses strict json_schema, the projected schema, low reasoning,
include_reasoning=false, max_completion_tokens=4096, n=1 and stream=false. No
tools, alternative models, paid fallback, provider URLs or automatic retries.
Hiding reasoning does not eliminate its token consumption. The actual HTTP body
is capped at 80 KiB independently of the earlier diagnostic envelope.

HTTPX phase limits: connect 10 seconds, read/write/pool 30 seconds. Check elapsed
60-second deadline between decoded chunks and at completion; retained body cap
256 KiB. These are not a preemptive total wall-clock timeout. No redirects,
proxy inheritance or raw provider-body/error logging; streams/clients close.

Only a single assistant choice with the expected model, index and stop finish
state yields LlmResponse. Length means truncated, filtering/refusal means refused,
tool output or malformed envelopes fail. Raw content is not parsed/accepted as
an itinerary here: syntax/schema/reference acceptance belongs to Milestone 4.
Token counters are optional as a whole; absent usage stays unknown. Present
counts must be strict nonnegative integers with a coherent total; reasoning
usage, when reported, is a subset of completion, never added twice. Reasoning
text is neither retained in LlmResponse nor logged. Actual reasoning usage and
schema compatibility remain unverified until separately approved smoke calls.

## Milestone 2: bounded context and versioned prompt

Milestone 1 is human-committed as 2d8156a. PR #16's shared schemas/domain are
unchanged. prepare_proposal builds canonical compact JSON and a read-only private
candidate lookup using the existing opaque IDs; it never regenerates IDs, ranks,
drops or trims candidates. IDs are assigned by the trusted caller when creating
the shared context. The lookup resolves them back to CandidateContext; mapping
to location/provider/DB records remains future orchestration responsibility.

The versioned text template is itinerary-proposal-v1. Trusted instructions are
separate from serialized untrusted preferences/candidate text. Title is excluded
as unnecessary; source-policy tags are checked by the input contract but omitted
from model-visible candidates. Unknown cost/availability/duration is preserved.
This is structural isolation, not a guarantee the model resists every injection.
No tools, credentials, database writes, live provider or semantic acceptance is
added. Read-only lookup and hidden repr reduce accidental mutation/logging.

The provider-schema projection retains types, object properties, required,
additionalProperties=false, arrays and definitions/references. Explicitly omit
titles, date formats, patterns and collection/string bounds; those stay in local
Pydantic checks. Unexpected schema keywords fail closed instead of being silently
discarded. This projection's compatibility is mocked/tested software behavior,
not a claim Groq accepted the schema live. Milestone 3 must verify its wire envelope.

Prepared input bytes include system/user messages and projected response schema,
not just candidate JSON. Preserve the 64 KiB shared context and allow a separate
72 KiB full-envelope bound. The diagnostic conservative token reservation is
full UTF-8 envelope bytes + 4,096 completion tokens + 512 framing margin.
Completion includes reasoning; low effort does not create another allowance.
This intentionally pessimistic proxy is not measured tokenization or a provider
spending guarantee. It may reject some requests that would fit a tokenizer;
do not pretend byte counts are actual usage. fits_reference_free_tpm compares
only to the documented 8,000 TPM reference, not the actual account's allowance.

Measured envelope bytes / conservative reservation: one day/one candidate
2,140 / 6,748; fourteen days/56 ordinary candidates 13,800 / 18,408; maximum
Unicode context 65,199 / 69,807. The last two exceed the reference diagnostic.
These are not measured tokens or evidence of actual provider acceptance/rejection.

All valid contexts can be prepared offline up to the byte bound, including the
maximum trip; a false budget diagnostic does not alter trip/context data. Live
admission/account accounting remains later work and must return a clear capacity
failure rather than truncate data, call a paid model or upgrade. No ranking,
tokenizer stack, new quota infrastructure or provider-specific network is added.

## Shared PR #16 contract

Use [schemas](../../backend/app/schemas/itinerary_proposals.py) for input/runtime
validation and [immutable domain values](../../backend/app/domain/itinerary_proposals.py)
for PR #16. ItineraryProposalModel.to_domain() converts without importing
FastAPI, SQLAlchemy or a provider into the domain. PR #16 can construct synthetic
proposals without invoking a model. Share this reviewed contract commit with the
teammate before provider-specific work; human agreement is not inferred here.

PlanningContext v1 contains existing TripMetadata-compatible preferences and
1–56 synthetic CandidateContext records. Preserve the existing 1–14 inclusive
days, 4,000-character constraints, destination/timezone, travelers, interests and
integer USD minor units. Unknown costs are null with cost_source unknown;
explicit zero can be a known cost. Availability remains explicitly unknown.
Candidate labels are bounded to 120 characters, categories to 40. No provider
IDs, coordinates, credentials or URLs enter the candidate contract. data_source
permits synthetic only; caller claims of licensing do not authorize real content.

Candidate IDs match c_ plus 8–24 lowercase alphanumeric characters. Assign once
per generation context; retain the private mapping to trusted attributes outside
model output. IDs are unique and at least one distinct candidate is required per
day. At most four proposed activities per day, 56 total. This reconciles the old
40-candidate/56-activity mismatch without forcing reuse or restricting trip dates.

Model output contains days/date/activities/candidate_id/start_time/end_time only.
Dates are exact YYYY-MM-DD; times are local HH:MM, with start before end and no
overnight interval. Extra fields/empty collections/invalid formats are rejected.
The timezone comes from context, not the model. DTOs never claim feasibility.
ProposalResult carries schema_version, mock/live provenance, model identity,
feasibility=not_checked and the proposal. Application-assigned activity IDs and
resolved attributes belong to a later accepted-proposal envelope, not LLM output.

Milestone 1 structural validation does not claim candidate membership/date-range/
duplicate-output checks: those are explicit service semantic checks in Milestone
4. PR #16 owns overlap/travel/hours/budget/DST feasibility. Neither PR should
independently redefine these shared types. Routing uses the existing directed
route contract, not LLM-invented durations.

## Limits and measured maximum contexts

Application context cap: 65,536 UTF-8 bytes. This is separate from provider token
admission. No silent shortening of existing trip data, candidate collections or
required dates. Pure offline serialization tests measured:

| Context | Bytes |
| --- | ---: |
| One day, one candidate | 525 |
| Fourteen days, 56 ordinary synthetic candidates | 12,295 |
| Fourteen days, 56 maximum labels/categories, maximum destination/title, 4,000 constraints (four-byte Unicode) | 64,170 |

Tests also construct a 14-day/56-activity output and verify bounded serialization.
These measurements establish software bounds, not token counts/model capacity.
The previously proposed 1,000-character generation constraint limit is superseded:
all existing 4,000 characters remain valid context. The earlier 3,500-byte prompt
proxy is not a universal admission rule and is deferred for reconciliation in
Milestone 2 with full system/schema/context overhead. Do not label bytes/4 exact.

Proposed completion cap is 4,096 tokens INCLUDING reasoning and visible output.
Evaluate reasoning_effort=low, which Groq documents for GPT-OSS, but no real
reasoning usage or maximum-trip completion has been measured. Low does not mean
zero reasoning tokens; hiding reasoning would not make it free. A large context
may fit the model window yet exceed Free TPM. Milestones 2–3 must validate the
actual schema/prompt budget and token accounting before any live approval. If
the free account cannot process a large request, return a clear capacity failure;
do not truncate the saved trip or auto-upgrade. No oversized-live success claim.

## Offline behavior and proportional design

FakeLlmProvider selects one candidate per requested date at 09:00–10:00. It is
deterministic, does not optimize preferences or certify constraints, and uses no
provider/DB/network. Contexts lacking enough unique candidates are rejected.
Unknown data remains unknown. A mock fixture is not model-quality evidence.

Milestone 1 settings allow mock only. Ambient keys are ignored; live activation
and unknown model/mode/approval flags fail closed. The approved model identity
and proposed low reasoning/completion cap are configuration metadata, not live
integration. No HTTP adapter, prompt builder, limiter, service, REST endpoint,
database migration or frontend exists in this milestone. No dependency added.
Later implementation retains one fake, one Groq adapter, bounded requests and one
in-flight generation; no multi-agent framework, tokenizer stack or distributed
quota infrastructure without a demonstrated need.

## Concrete PR #18 grounding path

Do NOT transmit ordinary Google Places/Routes content to the LLM. Renaming or
paraphrasing content does not establish permission. Existing ADR 0017/0018 gates
remain in force for AI, saved content and PDF exports.

Before PR #18's real-data orchestration:

1. Select a permitted candidate source and record field-level processing,
   storage, attribution, redistribution and PDF rights in an ADR. Independently
   licensed OSM-based sources are a path to evaluate, not preapproved data.
2. Alternatively obtain permission for the exact Google workflow or evaluate
   Maps Experience Agent Tools' explicit grounding path. Keep its source links/
   grounded output distinct; its limited retention exceptions are not permission
   for editable persisted activity rows/PDF redistribution.
3. Add an explicit server-controlled permitted-source transformation with license
   evidence; do not trust a client data_source flag. Keep provider display data
   separate from application proposals and canonical saved user-authored fields.
4. Only after source rights AND LLM account/privacy approval, test permitted
   candidates with the real model. Synthetic-to-real LLM verification is not
   real-world-grounding verification. Until then PR #18 must remain fake-backed
   for affected data paths, rather than quietly send Google responses.

## Later milestones and evaluation

2. Bounded context/mapping, versioned prompt, schema/provider budget reconciliation.
3. Groq structured-output adapter and mocked transport/failure/token tests.
4. Syntax/schema/semantic acceptance, internal service and small usage guards.
5. Guarded reusable evaluation runner, runbook and final verification.

Three separately approved live calls are integration smoke tests only, not
comprehensive quality evidence. Reuse scenario definitions and metric outputs in
PR #21, count failures/timeouts in denominators and record prompt/model versions.
Do not add extra requests to create impressive benchmark results. No billing,
payment, upgrade or provider request is authorized by implementation approval.

## References

- [Groq reasoning effort](https://console.groq.com/docs/reasoning)
- [Model limits](https://console.groq.com/docs/model/openai/gpt-oss-20b)
- [Rate limits](https://console.groq.com/docs/rate-limits)
- [Structured outputs](https://console.groq.com/docs/structured-outputs)
- [Data handling](https://console.groq.com/docs/your-data)
- [Google terms](https://cloud.google.com/maps-platform/terms/maps-service-terms)
- [ADR 0017](0017-google-places-discovery.md), [ADR 0018](0018-routing-foundation.md)
