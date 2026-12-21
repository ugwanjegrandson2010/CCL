# SDK SKETCH — Emitter Contract

Goal: a tool adds CCL emission in <= 30 lines. Platforms: TS/Node/browser, Python, Go (planned).

## Install (TS example)
```
npm i @flowledger/sdk
```
```ts
import { Ledger } from "@flowledger/sdk";

const ledger = new Ledger({
  baseUrl: process.env.CCL_URL!,
  apiKey: process.env.CCL_KEY!,
  scope: "acme/payments/checkout",
  subjectSalt: process.env.CCL_SUBJECT_SALT!, // hashing only
});

// Emit
await ledger.emit("context.switch", { from: "slack", to: "jira", gap_ms: 1200 });
await ledger.emit("meeting.minute", {}, { ma: 1.0 });
await ledger.flush();
```

## Subject hashing
SDK hashes subject identifiers locally:
```
subject = sha256(orgSalt + ":" + canonicalId).slice(0, 16) // hex
```
Raw identifier never leaves device. Server cannot reverse without salt (held by org).

## Batching + offline
- Default batch size 100, flush interval 5s, max buffer 10k, exponential backoff on failure, drops oldest only if buffer full (counter increments `dropped_events` metric).

## Auto-instrumentation helpers (opt-in)
- `trackAppToggle(element)` (browser)
- `withMeeting(meetingId, fn)` (time a block as meeting minutes)
- `decisionTracker.openQuestion(id)` / `.decide(id, recordRef)`
These keep emission code small and consistent.

## Budget gate client
```ts
const res = await ledger.gate({
  changeId: "add-lucidchart",
  predictedDeltaMa: 480,
  rationale: "diagramming reduces search.friction",
});
// { pass, reason, budgetState }
```
Gate is advisory to start (warn), enforceable once an org toggles `enforce: true`.

## Management API (goals/SLOs)

Goals and SLOs are objective-layer resources over the same event stream.
The reference server exposes create/read/list/update:

```
POST /v1/goals        {scope,title,kind?,target_ma?|target_pct+baseline_ma?,window?,owner?,start_at?,end_at?,note?,contributors?,credits?}
GET  /v1/goals?scope=&status=&lifecycle=
GET  /v1/goals/{id}
POST /v1/goals/{id}   partial update
POST /v1/slos         {scope,name,metric?,window,target_ma,warning_ma?,critical_ma?,owner?,severity?,active?,valid_from?,note?,contributors?,credits?}
GET  /v1/slos?scope=&status=&active=
GET  /v1/slos/{id}
POST /v1/slos/{id}    partial update
```

Evaluations are derived on read from trailing windows (day/week/sprint =
1/7/14 days), using the latest budget contributors/credits unless the goal/SLO
stores overrides.  Goal statuses: `upcoming`, `achieved`, `at_risk`,
`breached`, `missed`.  SLO statuses: `ok`, `warning`, `breached`,
`inactive`.  Responses include the resource plus an `evaluation` object
(current/target/remaining/utilization/burn/progress/evaluated_at).  Invalid
bodies are 422; unknown IDs 404.

Python SDK example:

```python
goal = L.create_goal(scope="acme/payments", title="Cut CC 15%",
                     kind="reduce_cc", target_pct=15, baseline_ma=390.25,
                     window="week")
print(goal["evaluation"]["status"])
print(L.goals(scope="acme/payments", status="achieved"))
print(L.slos(scope="acme/payments", active=True))
```

The TS SDK can call the same endpoints with its fetch/JSON helpers; the HTTP
contract above is the reference.  See GOALS_SLOS.md for the full semantics,
data model, dashboard, seed, tests, and limits.

## Conformance
Self-test suite published; vendors can run `ccl-conformance` CLI and badge results.
```
npx ccl-conformance --emitter ./my-adapter --level 2
```
