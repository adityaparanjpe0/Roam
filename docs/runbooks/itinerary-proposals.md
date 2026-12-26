# Itinerary proposal evaluation — PR #15

Internal proposals only: no frontend, endpoint, DB writes, feasibility engine or
real-world Google grounding. See [ADR 0019](../adr/0019-structured-itinerary-proposals.md).

## Offline checks

From backend/, using the existing locked environment:

```sh
uv run --locked python -m scripts.evaluate_itinerary_proposals
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy app scripts
```

The evaluator defaults to the fake even if ambient live flags/key exist. It
temporarily selects offline settings in its own process and restores them.
No .env edit, Google data, provider request or API/DB startup is needed. Eight
synthetic cases cover sightseeing, food/culture, unknown information, budget,
limited candidates, unsupported-venue instructions, injection text and large
context. Fake success is software evidence, not a model-quality benchmark.

Pytest's existing autouse fixture denies live HTTPX transports. All Groq tests
use MockTransport or stubs. CI/GITHUB_ACTIONS forbids live generation/evaluation.
PostgreSQL tests require explicit isolated-test setup; skipped tests are not passes.

## Configuration and secrets

Existing names: LLM_MODE, LLM_LIVE_ACCESS_APPROVED, LLM_MODEL and GROQ_API_KEY.
Normal runtime remains LLM_MODE=mock and LLM_LIVE_ACCESS_APPROVED=false.
LLM_MODEL is allowlisted to openai/gpt-oss-20b. Live smoke CLI separately reads
APP_ENV=development and constructs explicit GroqAccess. Key presence never enables
live access; no standard paid-mode fallback, automatic upgrade or alternate model.
Never use a VITE_ key. The actual .env is ignored and untracked, verified without
printing its values. Do not overwrite it or commit downloaded credentials.

### Reviewed application inference (PR #19 M10)

The generation coordinator uses the reviewed proposal service only when the
server supplies a trusted reviewed profile. Normal startup has no such profile.
The synthetic evaluator below cannot qualify Chicago. See the
[M17 gates](../pr19-final-review.md) before any separately authorized experiment;
use server-side `APP_ENV=development`, `LLM_MODE=groq`,
`LLM_LIVE_ACCESS_APPROVED=true`, the pinned `LLM_MODEL=openai/gpt-oss-20b`
(the default if unset), and an approved `GROQ_API_KEY`. CI rejects this path.
It rebuilds the rights-checked v3 context from trusted discovery, and does not
turn failures into mock success. Synthetic v2 and the separate explicit
diagnostic CLI are unchanged.

One process admits one in-flight request, two attempts and 8,000 conservative
reserved units per 60-second window, and ten attempts per UTC day. The 4,096
completion cap includes reasoning. Failed admitted requests are not refunded.
The adapter uses 10 s connect and 30 s HTTPX operation timeouts with a 60 s
deadline checked at headers and between chunks; this is not asynchronous
cancellation of a blocking operation. Process restarts and other processes
have independent counters. Check actual free-only account access and limits
before enabling; counters are not an account-wide spending cap.

The user reports Free access without billing. That is not account-side verification
by the evaluator. Verify no payment method/Developer upgrade before live approval.
Neither CLI acknowledgment flags nor key strings prove tier or a dollar cap.

## Approved smoke result — 2026-12-07

### Final prompt-v2 remaining-scenario verification

The human explicitly approved two additional requests only. The evaluator used
--remaining-two-requests --confirm-two-requests --confirm-free-account
--show-proposals, selecting food_culture and unknown_information only. Exactly
two requests, one 61-second pause, zero retries/corrections. Both accepted with
parse/schema/reference/date checks passing and no unsupported references.

| Scenario | Input | Completion | Total | Reasoning subset | Latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two-day food/culture | 724 | 142 | 866 | 47 | 751.63 ms |
| Unknown cost/availability | 683 | 85 | 768 | 27 | 553.83 ms |

Accepted proposals: food/culture March 1 c_00000000 10:00–12:00, March 2
c_00000001 14:00–16:00; unknown-information March 1 c_00000000 10:00–12:00.
All dates are 2027 and times destination-local America/New_York. Source facts
remain null/unknown; chosen times are not claims about real operating hours.
These are authored synthetic candidates, not Google content.

Combined v2 evidence across separately approved runs: three requests, three
accepted smoke cases, 2,090 input + 320 completion = 2,410 total reported tokens;
109 reasoning tokens included in completion. Earlier v1 failures remain reported
below; five total requests across all approved PR #15 experiments, including
those two failures. Do not combine revisions into a model-quality benchmark or
hide the failures. No further calls are authorized by completing this run.

Actual account-side charges remain manual (human confirmed Free/no billing);
the runner does not read billing or claim a measured dollar balance. Default
mock/false settings remain preserved. No billing/payment/upgrade action occurred.

Final review: no blocking issue found in scoped current source/tests, no new
dependencies or auth/database/frontend changes. Secret-pattern checks found no
matches in changed files; this is not exhaustive secret/CVE auditing. Remaining:
isolated PostgreSQL URL absent (136 local tests skipped), hosted CI/teammate
review, production/privacy decisions, conservative capacity limitations for large
contexts, and PR #16 feasibility / PR #17 licensed orchestration/persistence.
No general model-quality, real-world-grounding or production-ready claim.

### Prompt v2 single-request retest: accepted

Separately approved retest executed once, no retries: openai/gpt-oss-20b, prompt
itinerary-proposal-v2, low effort, completion cap 4096. Returned one synthetic day
2027-03-01 with candidate c_00000000 at 10:00–11:30. JSON, local schema,
candidate references, dates and proposal acceptance all passed; zero validation
issues or unsupported references. Usage 683 prompt + 93 completion = 776 total;
35 reasoning tokens included in completion. Latency 677.26 ms.

This reproduces a valid proposed-time response after v2 and resolves the observed
unknown-time failure in this smoke case only. No general reliability/model-quality,
feasibility, real-world grounding, large-trip or budget-compliance claim. Only
the one-day case ran; original multi-day/unknown-information live cases remain
unverified. Mock/false defaults were checked and preserved. Billing status remains
human-confirmed Free; account-side charges were not independently inspected.
No extra request is authorized. Total PR #15 live calls: three across three
separately approved experiments (two rejected v1, one accepted v2).

### Approved prompt fix, offline verification only

Current template is itinerary-proposal-v2. It explicitly requires chosen local
24-hour HH:MM schedule times, forbids unknown/null/seconds/offsets in those fields,
and distinguishes those choices from unknown factual cost/hours/availability.
It includes a concise valid JSON example whose IDs/dates must be replaced with
actual context values. v1 is retained for reproducibility, not used at runtime.

Both local time fields now have descriptions preserved by the provider-schema
projection. Only metadata changed; regex, start-before-end, dates, candidate
membership, duplicates and other local checks are unchanged. Groq docs show
description support but do not explicitly establish regex/time-format enforcement
for this model's strict subset. No unsupported pattern/format keyword or large
time enum was added. Descriptions guide the model, not a validation guarantee.

Full v2 envelope bytes / conservative reservation: sightseeing 2695/7303,
food/culture 2916/7524, unknown-information 2695/7303. All three fit the 8000
reference proxy without truncation; actual account token usage remains unknown.
No v2 live request has been executed. The prepared single diagnostic command
below uses v2 automatically, same model/low effort/4096 cap and zero retries;
it still requires separate approval. Successful v2 generation is not yet proven.

### Separately approved single-request diagnostic

One additional approved call, no retry, returned one day (2027-03-01) and
candidate c_00000000 with start_time=unknown and end_time=unknown. Local HH:MM
validation correctly rejected it. Errors: days.0.activities.0.start_time and
end_time (value_error), days.0.activities and days (too_short). The raw arrays
were nonempty; enclosing errors accompany nested invalid values.

Actual usage: 536 prompt + 128 completion = 664 total; 74 reasoning tokens are
included in completion. Latency 477.65 ms. Model openai/gpt-oss-20b, low effort,
4096 completion cap. One request, zero retries, no accepted proposal. Default
mock/false settings preserved; no billing change or Google content transmitted.

Confirmed immediate cause is invalid time strings, not date parsing. Likely
prompt contribution: unknown source facts versus proposed schedule times are
not sufficiently distinguished, and the provider schema permits any string.
Proposed minimal fix, not implemented in this diagnostic turn: clarify proposed
times in the versioned prompt and add provider-visible time-field descriptions.
Do not relax HH:MM/interval or candidate checks. Further live calls require new
approval. Cumulative PR #15 live requests: two, separately authorized experiments.

### Focused offline diagnosis after the failure

Valid ISO dates/HH:MM strings pass both json.loads + model_validate and
model_validate_json in the current models. ProposalModel is not globally strict;
no JSON-mode date coercion defect reproduced, and no validator was relaxed.
Full mocked Groq envelopes pass the real adapter and local acceptance for valid
content. Strict provider mode is correctly json_schema + strict=true with required
fields, additionalProperties=false and valid local $defs/$ref references.

The projection intentionally omits date/time/ID formats, array bounds and interval
rules handled locally. Mocked shape-valid examples with seconds in times, invalid
ID format, empty activities and reversed intervals reproduce INVALID_SCHEMA.
These are possible causes, not the confirmed cause of the original lost output.
Changing parsing mode or accepting looser values would not be an evidence-based fix.

Confirmed defect fixed: failed schema diagnostics were discarded. ProposalRejected
now carries bounded locations and Pydantic error types only, never input/msg/ctx.
Unknown field names are replaced with unknown_field to avoid reflecting secrets.
Normal reports/logs still do not expose rejected content. An explicit synthetic
diagnostic mode displays normalized returned JSON, actual-key-redacted, plus safe
validation issues. It uses only the first fixed synthetic case and rejects
three-request acknowledgments in this single-request mode. Invalid JSON is not
dumped, no provider envelope/reasoning/header is displayed, and size is bounded.

**Prepared, NOT approved/executed:** after renewed approval for one request only:

```sh
APP_ENV=development LLM_LIVE_ACCESS_APPROVED=true uv run --env-file ../.env --locked python -m scripts.evaluate_itinerary_proposals --live-groq --diagnostic-one-request --confirm-one-request --confirm-free-account
```

No automatic retry and no between-case sleep, since there is only one case.
Model/4096 cap/low effort remain unchanged; default mock configuration is preserved.
This run is necessary to identify the actual failing field; offline reproductions
cannot recover the previous output. Stop afterward, even if rejection recurs.

The human confirmed Free status and explicitly approved up to three requests.
Executed once with openai/gpt-oss-20b, low effort, completion cap 4096, no retries.
The first sightseeing response was parseable JSON but rejected by local proposal
validation as INVALID_SCHEMA. Stopped immediately: one request, two not run.
The 61-second between-case pauses were not reached because no next call occurred.

| Case | Parse | Local schema | References/dates | Input / completion / total tokens | Reasoning subset | Latency |
| --- | --- | --- | --- | --- | --- | --- |
| Sightseeing | Pass | Fail | Not assessable after schema rejection | 536 / 151 / 687 | 97 | 604.35 ms |

No accepted itinerary exists to display for this run. Rejected content was not
retained by the evaluator, so the exact failed field is unknown; do not invent
a root cause or claim native schema shape was necessarily broken. Local checks
include formats and invariants beyond the projected provider schema. Reference/
date stage flags false in the report represent no successful assessment, not
proof of wrong candidate IDs/dates. Reported usage was captured despite rejection.
Free account status is human-confirmed; actual account-side charge evidence is
still manual. Default mock/false settings were preserved. No Google data sent.
No retry or remaining call will run without renewed approval after this failure.

The --show-proposals option now displays accepted synthetic proposals only and
is opt-in; default reports remain metrics-only. It cannot recover rejected output
from an exited process. A diagnostic improvement and another separately approved
smoke run are required to identify/fix the precise rejection and prove generation.

## Original proposed live experiment

Exactly three planned scenarios, at most one request each:

1. One-day synthetic sightseeing, one candidate.
2. Two-day synthetic food/culture, two candidates.
3. One-day synthetic unknown-cost/availability, one candidate.

All inputs are authored synthetic fixtures in
[the evaluator](../../backend/scripts/evaluate_itinerary_proposals.py), not Places/
Routes results. No account/user identity, DB UUID, real itinerary, credentials or
Google-derived content is included. The schema/prompt are the same as offline
tests. These three calls are integration smoke checks, not comprehensive quality
evidence. The scenario/report format is reusable for PR #21.

After explicit approval of Free configuration/model and maximum three requests,
from backend/ on macOS/zsh, use this single command with temporary environment:

```sh
APP_ENV=development LLM_LIVE_ACCESS_APPROVED=true uv run --env-file ../.env --locked python -m scripts.evaluate_itinerary_proposals --live-groq --confirm-three-requests --confirm-free-account
```

GROQ_API_KEY stays in the existing ignored .env; do not paste it into the command
or chat. Keep LLM_MODE=mock and LLM_MODEL=openai/gpt-oss-20b in normal configuration.
The prefix applies only to the child command; no persistent setting change is
needed. If effective approval/configuration is wrong, the CLI fails before calls.

The evaluator pauses 61 seconds between independent cases to respect conservative
minute reservations. Expect roughly two minutes of deliberate waiting plus model
time. Do not restart because it appears idle: reruns add requests beyond this
approval. No automatic retries or corrective generation. The first provider,
admission or proposal error stops live evaluation; later cases are marked not_run.
No billing/availability/configuration issue may trigger a new request or upgrade.
The tool's guard is process-local and not shared across repeated CLI processes.

At most 4,096 completion tokens/call INCLUDING reasoning; effort low. Published
Free TPM/account limits still apply. No full-size 14-day live test is approved.
Groq usage counters are recorded when available; missing/rejected-envelope usage
is unknown, not zero. Reasoning is a subset of completion, never added twice.
The report deliberately leaves billing_impact=manual_verification_pending for live
runs. Verify actual usage/charges in the account privately; output cannot prove $0.

## Metrics and interpretation

Machine JSON includes mode, model, prompt version, low reasoning/completion cap,
planned/started/not-run cases, actual adapter attempts, zero corrective calls,
stage validity, candidate counts, optional token counters, latency and safe errors.
No full prompt, output itinerary, reasoning text, candidate labels or key is logged.
The recorder retains a successful adapter response only long enough to assess
metrics, including when application acceptance later rejects it.

Rates json_valid/schema_valid/references_valid/dates_valid/accepted use every
started case as denominator. Provider failure counts false, not excluded.
Not-run cases are explicitly reported, not presented as successful attempts.
references_valid requires membership AND no duplicate references. Unsupported
reference rate counts unsupported emitted references / all schema-valid emitted
references; null when no references are measurable. Duplicate-only rejection can
therefore have zero unsupported rate while references_valid=false.

Schema/date/reference metric assessments describe observable proposal properties;
accepted is the service outcome. Malformed/refused/truncated responses may not
yield measurable content or usage. All such failures remain in case-rate denominators.
Latency includes the service/adapter work for a case, excludes the deliberate
between-case wait, and is not a benchmark of network speed alone. Accepted does
not mean overlap, opening hours, travel time, budget or DST feasibility passed.
It always remains feasibility=not_checked for PR #16.

The CLI exits 0 only when every started/planned case is accepted; otherwise 1.
Record the exact commit, prompt/model and settings with any private smoke report.
Do not compare unconstrained prompts or run more cases without a new request
allowance. Do not claim synthetic fixtures measured LLM quality, zero retention,
production readiness or real-world grounding.

## Remaining gates

- Separate live approval and actual Free account/privacy/usage evidence.
- PR #16 deterministic feasibility and PR #17 owner-scoped orchestration.
- Licensed real-world candidate transformation and storage/PDF rights before
  transmitting external content. Ordinary Google content remains excluded.
- Hosted CI/teammate review and isolated PostgreSQL evidence where applicable.
