# SPEC — Coordination Cost Ledger (v0.1 draft)

```mermaid
sequenceDiagram
  participant Tool
  participant SDK
  participant Gateway
  participant Ledger
  Tool->>SDK: emit("context.switch", attrs)
  SDK->>SDK: hash subject; buffer
  SDK->>Gateway: POST /v1/events (batch)
  Gateway->>Gateway: validate envelope, dedup
  Gateway->>Ledger: append
  Ledger->>Ledger: update scope CC + threshold check
  Ledger-->>Gateway: accepted counts
  Gateway-->>SDK: 200 {accepted, rejected}
  Note over Ledger: Gate eval on demand: reads budget state
```
## 1. Design principles
- Events are **content-free**. They describe *that* a coordination action occurred and its structural cost, never *what* was said.
- Units are **minutes of attention** (MA). 1 MA = one minute of one human's attention. Convert using documented weights; keep integer MA to avoid false precision.
- Append-only. Corrections are compensating events, not edits.
- Streams are namespaced: `org/team/project` or arbitrary `scope` string.
- Every event has `schema_version`, `emitter_id`, `emitter_version`, `scope`, `timestamp` (RFC3339 UTC), `id` (ULID).
- Clock skew: emitters send monotonic `seq` per scope; server reconciles.

## 2. Event kinds (core, v0.1)
Weights (MA) are defaults; budgets are expressed in MA and can override weights per scope.

| kind | meaning | default MA | fields |
|---|---|---|---|
| context.switch | switching between distinct tools/tasks | 2.0 | from, to (tool ids), gap_ms? |
| app.toggle | explicit toggle to another app | 0.25 | from, to |
| notification.received | notification arrived (attended or not) | 0.5 | channel (email/chat/inapp), attended (bool) |
| notification.interrupted | notification interrupted active work | 1.5 | channel |
| meeting.minute | one minute of meeting attendance | 1.0 | meeting_id, attendees_count (local)?, format (sync/async) |
| meeting.unnecessary | attendee self-flagged unnecessary | 1.5 | meeting_id (penalty marking) |
| decision.latency | time from question to logged decision | derived | question_id, opened_at, decided_at, decision_record_ref |
| decision.recorded | a decision got logged durably | -1.0 (credit) | decision_record_ref |
| task.handoff | work passed between humans/agents | 3.0 | from, to (role ids, not names), handoff_ref |
| search.friction | time spent searching for info | 1.0/5min | duration_ms |
| tool.login | auth/context re-establishment | 0.5 | tool |
| policy.change | change event that itself caused an MA cost | 0 (marker) | change_id, predicted_delta_ma |

Notes: negative MA (credit) allowed only for `decision.recorded` and `saving.attributed`.

Additional:
- `saving.attributed { change_id, amount_ma, evidence_ref }` — credits an improvement.
- `burnout.signal` (opt-in, aggregate) — declared overload; weight 0 (marker) feeds qualitative dashboards only, never budgets auto.

## 3. Event envelope (JSON)
```
{
  "schema_version": "0.1",
  "id": "01HV...",
  "timestamp": "2026-10-10T12:00:00Z",
  "seq": 42,
  "scope": "acme/payments/checkout",
  "subject": "team:payments-platform",   // who, pseudonymized id
  "emitter": {"id":"slack-bridge","version":"1.2.3","org":"acme"},
  "kind": "context.switch",
  "ma": 2.0,
  "attrs": {"from":"slack","to":"jira","gap_ms":1200},
  "trace": {"change_id":"CHG-42","experiment":"async-pilot"}  // optional attribution
}
```

Rules:
- `subject` must be a pseudonymous id; never raw email/name. Client side hashes with org salt.
- `attrs` keys are whitelisted per kind; unknown keys rejected by reference server but spec allows extension kinds under `x.*` namespace.

## 4. Budgets
Budget document (YAML/JSON):
```
scope: acme/payments
window: week
ceiling_ma: 12000
thresholds: [0.6, 0.85, 1.0]
contributors: [context.switch, meeting.minute, notification.interrupted, task.handoff, search.friction]
credits: [decision.recorded, saving.attributed]
gate: { on_override_require: "manager", audit: true }
```
- Server computes rolling CC per window per scope, contributes partial credit for sub-scopes.
- Alert at thresholds. At 1.0, `gate` locks cost-increasing actions until override recorded.
- Budgets inherit: org > division > team > project, each can tighten, never loosen beyond parent (policy option).

## 5. APIs (reference)
- `POST /v1/events` (batch) — idempotent by id; returns accepted/rejected counts.
- `GET /v1/streams/{scope}?from=&to=` — events.
- `GET /v1/reports/{scope}?window=` — aggregates, top contributors, decision latency distribution.
- `POST /v1/budgets` / `GET`
- `POST /v1/gate` `{scope, change_id, predicted_delta_ma, rationale}` -> `{pass, reason, budget_state}`
- `GET /v1/attribution/{change_id}` -> before/after CC delta with confidence interval.
- Goals/SLOs: `POST /v1/goals` / `GET /v1/goals?scope=&status=&lifecycle=` / `GET|POST /v1/goals/{id}`; `POST /v1/slos` / `GET /v1/slos?scope=&status=&active=` / `GET|POST /v1/slos/{id}`. Derived trailing-window evaluations; see GOALS_SLOS.md.

## 6. Privacy posture
- Default mode (Aggregate): store only aggregates per scope/window; raw events purged after 7 days unless retention opted in.
- Opt-in Granular: scoped access, role-based, audit-logged.
- No content field exists in the schema; any emitter adding content violates spec and gets flagged.
- Subject ids are pseudonymous; org holds salt; aggregation suppresses small cells (k>=5).

## 7. Versioning
- Semver on schema. Backwards-compatible additions in minor; kind removal/weight semantic changes in major.
- Emitters declare supported schema range; server negotiates down.
- `x.*` kinds are community extensions; promotion to core via RFC PR + 2 adopters + review.

## 9. Validation & edge cases (bug-reduction annex)

### Identity & dedup
- `id`: ULID, globally unique. Server dedups by `id` (primary) and by `(emitter.id, scope, seq)` (secondary). If same key but differing payload -> `409 conflict`, event rejected, counted in `rejected`.
- `seq`: monotonic per `(emitter, scope)`; out-of-order within 5-min window accepted and reordered; gaps > 1000 or negative -> `422`.

### Subject
- Recommended hash length 32 hex (128 bits). Minimum accepted 16 hex. Server does not enforce hashing correctness beyond regex (`^[0-9a-f]{16,64}$`); org attests via conformance.

### Amount (ma) rules
- Default per kind applies if omitted. If provided, must be finite and within `[-1000, 1000]`.
- Negative `ma` allowed only for kinds `decision.recorded` and `saving.attributed`; otherwise `422`.
- `x.*` kinds may carry negative only if declared in an extension manifest; else non-negative.

### Prohibited content
- `attrs` keys denylisted: `text, body, content, message, subject, body_text, url_query, raw`. Unknown keys allowed but scanned; events with denylisted keys rejected `400`.
- Top-level `content`/`message`/`text` keys rejected `400`.

### Small-cell & aggregation
- Aggregates with `distinct_subjects < k (default 5)` return `null` for subject-derived fields; never zero.
- Retention: raw events purged per mode; aggregates persist (non-identifying).

### Budget & gate edge cases
- `predicted_delta_ma` required; missing -> `422`, no evaluation.
- Override requires role; expired tokens -> `401`; duplicate override within 24h deduped.
- Inheritance: child ceiling cannot exceed parent; API rejects `422`.

### Attribution
- Requires >= 7 days pre and post; otherwise `status: insufficient_data`.
- Use matched control scope when available; reported with confidence interval; no causal claim if CI crosses zero.

### Conformance & clock
- Server clock is authoritative for windowing; emitter timestamps only informational; skew > 10 min warns.
- Cold start: anomaly detection activates after 14 days of data for a scope.

## 8. Conformance
- Level 1 (Emit): emits core kinds correctly.
- Level 2 (Budget): ingests + computes budgets.
- Level 3 (Gate): implements budget gate API.
Certification badges help vendors signal CC-friendliness ("CC-neutral", "CC-certified").
