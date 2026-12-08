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

The user reports Free access without billing. That is not account-side verification
by the evaluator. Verify no payment method/Developer upgrade before live approval.
Neither CLI acknowledgment flags nor key strings prove tier or a dollar cap.

## Approved smoke result — 2026-12-07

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
