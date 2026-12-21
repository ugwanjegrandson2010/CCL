# GOALS & SLOs — Objective Layer for Coordination Cost Ledger

This document specifies the goals and service-level objectives (SLOs) built on
top of the Coordination Cost Ledger (CCL) event stream.  The ledger records
coordination cost in minutes of attention (MA); goals and SLOs turn that
record into objectives a team can own, budget, and gate against.

The reference implementation adds:

* `goals` — voluntary targets with a measurement window, an owner, and a
  start/end period.
* `slos` — standing ceilings with warning/critical thresholds and an active
  flag.
* derived evaluations (current MA, target, remaining, utilization/burn,
  progress, status) computed on read from the append-only events.
* HTTP endpoints, a dashboard card, seed data, SDK helpers, and contract
  tests.

Nothing here changes the event envelope or the budget/gate semantics.  Goals
and SLOs consume the same scope, contributors, and credits as a budget.

## 1. Why this layer exists

CCL measures coordination friction.  Measurement without an objective is
still just reporting.  The design-partner goal in the CCL dossier is concrete:
prove a **>= 15% CC reduction on one flow** with a before/after attribution.
A team cannot manage that goal with a budget alone; it needs a target, a
baseline, a window, an owner, and a status.  Likewise, a team needs a standing
service-level objective — "weekly CC for this team stays under 15,000 MA" —
with warning and breach thresholds, not only an advisory gate.

Goals are voluntary and time-boxed.  SLOs are standing and alertable.  Both
are evaluated from the same event stream, so a goal and an SLO for a scope
cannot drift apart on accounting rules.

### Design-partner goal (example)

```
title:   Async-default pilot: cut CC 15%
kind:    reduce_cc
target:  15% reduction versus the first week's baseline
window:  week
owner:   payments platform
period:  start today-7d, end today+30d
```

The seed creates this goal for `acme/payments`, plus standing weekly SLOs for
the three demo teams and one deliberately tight growth alert.  The dashboard
shows the goal's current/target/remaining/progress and the SLOs' status,
burn, and thresholds.

## 2. Concepts and semantics

### 2.1 Windows

`window` is the measurement window used for the trailing evaluation:

| window | trailing days |
|---|---|
| `day` | 1 |
| `week` | 7 |
| `sprint` | 14 |

The evaluation is **trailing**: the last N calendar days from the server
clock.  The existing budget/gate uses a 7-day trailing window; goals/SLOs
follow the same clock and event-timestamp convention.  A goal's `start_at`/
`end_at` define its pilot period, while the measurement is the current
trailing window.  This keeps the accounting simple and consistent with the
ledger; for a multi-week cumulative target, create one goal per window or use
a window that spans the target (e.g. `sprint` for a two-week target).

### 2.2 Goal target modes

A goal has exactly one target mode:

* **absolute MA** — `target_ma` is the allowed CC for the window.  The goal
  is achieved when current MA is at or below the target.
* **percent reduction** — `target_pct` (0–100) plus `baseline_ma` defines
  `target_ma = baseline_ma * (1 - target_pct / 100)`.  The dashboard also
  reports improvement versus the baseline.

Providing both `target_ma` and `target_pct` is rejected; a percent target
requires `baseline_ma`.  Targets must be positive.

### 2.3 Contributors and credits

A goal/SLO inherits the scope's latest budget `contributors` (cost kinds) and
`credits` (negative/offset kinds) when the request does not override them.
The budget's accounting is therefore shared: if a kind is a contributor for
the budget, it counts for the goal/SLO; credits reduce the total.  Explicit
`contributors`/`credits` arrays override the budget for that objective.  An
explicit empty array means zero for that side.  With no budget, all event
kinds count (and no credits).

### 2.4 Evaluation rules

Goal status, evaluated on the current trailing window:

| condition | status |
|---|---|
| now < start_at | `upcoming` |
| now > end_at and current <= target | `achieved` |
| now > end_at and current > target | `missed` |
| current <= target | `achieved` |
| current > target * 1.5 | `breached` |
| otherwise | `at_risk` |

The 1.5x factor is the breach threshold for a goal; the status remains
`at_risk` between the target and 1.5x.  A goal that is already at target is
`achieved` (the objective is met), not "on track"; use a new/harder goal to
raise the bar.

SLO status:

| condition | status |
|---|---|
| inactive | `inactive` |
| current > critical_ma | `breached` |
| current > warning_ma | `warning` |
| otherwise | `ok` |

Missing `warning_ma`/`critical_ma` defaults to 90% and 125% of the target.
`warning_ma` must be below `critical_ma` when both are supplied.  The SLO's
`severity` (`warning` or `critical`) records the alert severity; the status
is derived from the thresholds.

Common evaluation fields:

* `current_ma` — trailing contributors plus credits.
* `target_ma` — the resolved absolute target.
* `remaining_ma` — target minus current (negative when over).
* `utilization` — current / target (SLO `burn_rate` is the same value).
* `progress_pct` — for a percent goal, improvement versus baseline; for an
  absolute goal, 100 when under target and reduced when over.
* `window_days`, `evaluated_at` — the measurement window and evaluation time.

Goal views also include `target_pct`/`baseline_ma` when the target was
specified as a reduction; SLO views include the stored warning/critical
values (which may be null; the evaluation fills the effective thresholds).

### 2.5 IDs, updates, and lifecycle

IDs are human-readable and stable: `GLD-0001` for goals, `SLO-0001` for SLOs,
allocated per table.  Goals have a `lifecycle` of `active` or `archived`;
archiving does not delete the objective or its evaluation.  SLOs have an
`active` boolean; deactivating yields `inactive` without deleting the SLO.

Updates accept the same fields as creation (target modes included; when a
target is changed, the other mode is cleared so the goal cannot end up with
both).  Updates return the refreshed view with its evaluation.  Unknown IDs
return 404; invalid bodies return 422 with `{"error": "..."}`.

## 3. HTTP API (reference)

All request/response bodies are JSON.  The reference server uses the existing
no-auth local posture; an API key header is accepted by the SDKs but not
enforced by the reference server.

### Goals

`POST /v1/goals` — create.

```json
{
  "scope": "acme/payments",
  "title": "Async-default pilot: cut CC 15%",
  "kind": "reduce_cc",
  "target_pct": 15,
  "baseline_ma": 390.25,
  "window": "week",
  "owner": "payments platform",
  "start_at": "2026-12-14T00:00:00Z",
  "end_at": "2027-01-20T00:00:00Z",
  "note": "Design-partner goal."
}
```

Response `201`: the goal view with `evaluation`.  Absolute targets use
`target_ma` instead of `target_pct` + `baseline_ma`.

`GET /v1/goals?scope=acme/payments&status=achieved&lifecycle=active` —
list.  `status` filters the live evaluation status (`upcoming`,
`achieved`, `at_risk`, `breached`, `missed`); `lifecycle` filters
`active`/`archived`.  Omit both for all goals in the scope.

`GET /v1/goals/{id}` — one view.

`POST /v1/goals/{id}` — update.  Supported fields: `title`, `kind`,
`target_ma`/`target_pct` + `baseline_ma`, `window`, `owner`, `lifecycle`,
`start_at`, `end_at`, `note`, `contributors`, `credits`.  Omitted fields are
kept.  Returns the refreshed view; 404 for an unknown ID; 422 for invalid
values.

Example:

```bash
curl -s -X POST localhost:8731/v1/goals \
  -H 'Content-Type: application/json' \
  -d '{"scope":"acme/payments","title":"Cut CC 15%","kind":"reduce_cc",
       "target_pct":15,"baseline_ma":390.25,"window":"week"}'
```

### SLOs

`POST /v1/slos` — create.

```json
{
  "scope": "acme/payments",
  "name": "Weekly CC ceiling",
  "metric": "coordination_cost",
  "window": "week",
  "target_ma": 15000,
  "warning_ma": 12000,
  "critical_ma": 15000,
  "owner": "team",
  "severity": "warning",
  "active": true
}
```

Response `201`: the SLO view with `evaluation`.

`GET /v1/slos?scope=acme/payments&status=warning&active=true` — list.
`status` filters the live evaluation status (`ok`, `warning`, `breached`,
`inactive`); `active` filters `true`/`false`; omit both for all SLOs in the
scope.

`GET /v1/slos/{id}` — one view.  `POST /v1/slos/{id}` — update (`name`,
`metric`, `window`, `target_ma`, `warning_ma`, `critical_ma`, `owner`,
`severity`, `active`, `valid_from`, `note`, `contributors`, `credits`).

Example:

```bash
curl -s -X POST localhost:8731/v1/slos \
  -H 'Content-Type: application/json' \
  -d '{"scope":"acme/payments","name":"Weekly CC ceiling","window":"week",
       "target_ma":15000,"warning_ma":12000,"critical_ma":15000}'
```

### Validation and errors

* Missing/invalid `scope`, `title`/`name`, `kind`, `window`, `lifecycle`,
  `severity`, or target -> `422` with an `error` string.
* `end_at` must be after `start_at`; targets positive; a percent target
  requires a baseline; `warning_ma` must be below `critical_ma`.
* Unknown IDs -> `404`.
* The scope is created implicitly if it does not exist (same as budgets/gate);
  a goal/SLO for a new scope evaluates zero until events arrive.

The API is intentionally small: create/read/list/update and derived
evaluations.  There is no evaluation-history table or webhook yet; each read
recomputes current status from the event log.  See §8 for limits.

## 4. Data model and implementation

Additive tables in `impl/db/store.py` (the existing `init()` creates them;
existing databases gain the tables without data migration):

```
goals(
  id TEXT PK,                 -- GLD-0001
  scope_id INTEGER FK,
  title TEXT NOT NULL,
  kind TEXT NOT NULL,         -- reduce_cc|hold_cc|tool_consolidation|meeting_cap|other
  target_ma REAL,             -- resolved absolute target
  target_pct REAL,            -- optional reduction mode
  baseline_ma REAL,           -- optional baseline for reduction mode
  window TEXT NOT NULL,       -- day|week|sprint
  owner TEXT,
  lifecycle TEXT NOT NULL,    -- active|archived
  start_at REAL NOT NULL,
  end_at REAL NOT NULL,
  note TEXT,
  contributors TEXT,          -- optional JSON override
  credits TEXT,               -- optional JSON override
  created_at REAL NOT NULL
)

slos(
  id TEXT PK,                 -- SLO-0001
  scope_id INTEGER FK,
  name TEXT NOT NULL,
  metric TEXT NOT NULL DEFAULT 'coordination_cost',
  window TEXT NOT NULL,
  target_ma REAL NOT NULL,
  warning_ma REAL,
  critical_ma REAL,
  contributors TEXT,
  credits TEXT,
  owner TEXT,
  severity TEXT NOT NULL DEFAULT 'warning',
  active INTEGER NOT NULL DEFAULT 1,
  valid_from REAL NOT NULL,
  note TEXT,
  created_at REAL NOT NULL
)
```

`impl/domain/goals_slos.py` owns the domain logic: target construction,
trailing MA (reusing the budget contributors/credits or explicit overrides),
status thresholds, progress, and CRUD.  `impl/server/main.py` exposes the
HTTP routes and dashboard; `impl/seed.py` creates the demo objectives;
`impl/python_sdk/ccl/client.py` exposes management helpers.  The event log,
budgets, changes, overrides, and savings are untouched.

Evaluation reads events with `timestamp >= date('now', '-N days')` and sums
the resolved contributor/credit kinds.  The server clock is authoritative,
matching the existing budget/gate behavior.  Goals/SLOs are configuration;
evaluations are derived, so correcting events (compensating entries, never
edits) flows through automatically.

## 5. Dashboard

`/dashboard` has a **Goals & SLOs** card after the budget gate.  It contains:

* a goal form: title, kind, target mode (absolute MA or percent reduction),
  target/baseline, window, owner, and a create button;
* an SLO form: name, target/warning/critical MA, window, owner, and a create
  button;
* live lists with the evaluation status, target/current/remaining, a progress
  bar, owner, and dates (goals) or thresholds/burn (SLOs).

The dashboard loads the current scope's goals/SLOs on page load/refresh and
after creation.  Dynamic text is HTML-escaped.  Empty states say no goals/SLOs
for the scope and point at the form above.  Status colors follow
EXPERIENCE.md: sage/ink for within target, amber for warning/at risk,
vermillion for breached/missed.  No gamification, streaks, or confetti.

The dashboard is a local reference lens, not a multi-tenant RBAC product; the
API is the integration surface.

## 6. Seed data

`impl/seed.py` is re-runnable: it resets the three demo scopes' events,
budgets, goals/SLOs, and aggregates, then reseeds ~28 days of realistic events
relative to today (the previous fixed 2026-09-14 dates would have fallen out
of the trailing windows).

It creates:

* a design-partner goal for `acme/payments`: 15% reduction versus the first
  week's baseline, weekly window, owner `payments platform`, period
  today-7d through today+30d;
* a `Weekly CC ceiling` SLO for each demo team at 15,000 MA target,
  12,000 warning, 15,000 critical;
* a tight `Growth CC alert` SLO for `acme/growth` at 300/300/450 MA to
  demonstrate a warning/breach state.

The seed prints the counts, e.g. `Seeded 3 teams x 28 days into ... (1 goal,
4 SLOs)`.  Because the event data is synthetic and random, the goal's status
in a given run can be achieved/at_risk/breached; the API/tests cover the
transitions deterministically.

Run order:

```bash
cd impl
python3 seed.py
python3 -m server.main
# open http://127.0.0.1:8731/dashboard
```

## 7. SDKs

The Python SDK adds management helpers (the emitter methods are unchanged):

```python
from python_sdk.ccl.client import Ledger

L = Ledger("http://127.0.0.1:8731", "key", "acme/payments", "salt")
goal = L.create_goal(
    scope="acme/payments",
    title="Async-default pilot: cut CC 15%",
    kind="reduce_cc",
    target_pct=15,
    baseline_ma=390.25,
    window="week",
)
print(goal["evaluation"]["status"])
print(L.goals(scope="acme/payments", status="achieved"))
print(L.slos(scope="acme/payments", active=True))
```

The TS SDK can call the same endpoints (`/v1/goals`, `/v1/slos`) with its
existing fetch/JSON helpers; the reference server's contract is the HTTP API
above.  SDK methods use the API key header and return the JSON views.

## 8. Tests, verification, and limits

`impl/tests/test_goals_slos.py` adds contract tests for absolute/percentage
goals, goal date/status transitions (`upcoming`/`achieved`/`missed`),
validation (422), SLO thresholds (ok/warning/breached), SLO inactivation and
updates, list/status/lifecycle filters, 404s, and the dashboard card.  The
SDK tests cover the new create/list helpers.  The full reference suite is
25 tests (`python3 -m unittest discover -s tests -v` from `impl/`), all
passing in the reference run.

The CCL app is also exercised through the sandbox app runner (server + seed +
dashboard browser flow + tests) and, via the generated matrix workflow, on
Ubuntu/macOS/Windows.  See the final verification report for the actual runs.

Known limits of this objective layer:

* Trailing windows only (day/week/sprint); no arbitrary date ranges or
  cumulative multi-window goal totals in the reference evaluation.
* No evaluation-history table, alerting webhooks, or notification routing
  yet; reads recompute status.  Add an append-only evaluation/alert table
  before using this as an alerting system of record.
* Goals are per-window objectives; a multi-week reduction needs one goal per
  window or a window that spans the target.
* The dashboard is a local lens; the API is the integration surface.  The
  reference server does not enforce auth/API keys; put it behind your edge
  for real deployments.
* The seed resets the three demo scopes; do not point it at a database with
  production data for those scopes.
* Status thresholds are policy defaults, not law; organizations should
  review them (and the 1.5x goal breach factor) with their own risk/finance
  process.

## 9. Acceptance checklist

- [x] Goals and SLOs persist additively in SQLite and survive restarts.
- [x] Absolute and percentage targets; baseline-derived target MA.
- [x] Budget contributor/credit inheritance and explicit overrides.
- [x] Goal statuses (upcoming/achieved/at_risk/breached/missed) and SLO
      statuses (ok/warning/breached/inactive) from real events.
- [x] Create/list/get/update, status/lifecycle/active filters, 404/422.
- [x] Dashboard forms, live lists, progress/burn, escaping, empty states.
- [x] Re-runnable seed with the design-partner goal and SLOs.
- [x] Python SDK helpers + tests; TS/HTTP parity documented.
- [x] 25-test reference suite passing; sandbox app/matrix verification.