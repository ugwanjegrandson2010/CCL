# Coordination Cost Ledger (CCL)

+------------------------------------------------------------------------+
|                                                                        |
|                                 C C L                                  |
|                                                                        |
+------------------------------------------------------------------------+

> "If you can't measure the friction, you'll keep buying more tools to push through it."  
> Code name: `flowledger`. Status: reference implementation (v0.1) with goals/SLOs; sandbox/matrix verification. License target: Apache 2.0 (spec) + MIT (reference impl).

CCL is an **open accounting standard and reference implementation** for a kind of cost every company has and almost none measure: the coordination cost of knowledge work. Time-to-decision, flow minutes lost to context switching, interruption load, app toggles, meeting-minutes-per-outcome. These are treated as **first-class accounting entries** with budgets per team, project, or initiative, the same way dollars are tracked per cost center.

Any tool can emit them. Any org can budget them. Any agent can reason about them.

Why it could become an unpredictable force: it names a thing people feel but cannot price. The moment coordination cost becomes a budget line, every purchase decision, reorg, and AI rollout gets re-filtered through it. Vendors who raise cost get priced out. Teams who lower it get funded. That re-pricing is the leverage.

## Deliverables in this dossier
- VISION.md — manifesto and 10-year arc (read first)
- PRD.md — product requirements, positioning, success criteria
- PRIOR_ART.md — prior attempts and why they missed the pinnacle
- SCENARIOS.md — real-life quantified scenarios and failure modes
- EXPERIENCE.md — distinctive feel/look, voice, UX patterns
- SPEC.md — open wire/semantics spec for events + budgets
- ARCHITECTURE.md — reference implementation architecture
- SDK_SKETCH.md — emitter SDK contract and examples
- ROADMAP.md — adoption-led growth plan
- MASTER_PROMPT.md — build prompt for an AI coding agent
- GOALS_SLOS.md — goals/SLOs objective layer (API, data model, dashboard, seed, tests, limits)
- GOVERNANCE.md — spec governance and vendor neutrality
- examples/ — minimal emitter + verifier (to be generated during build)

## Core invariant
`cost >= value` must be computable from emitted events alone, without access to the underlying communications. Privacy first; aggregates first; opt-in granular.

## Goals & SLOs

The objective layer adds voluntary **goals** (time-boxed targets with an owner,
window, and period) and standing **SLOs** (ceilings with warning/critical
thresholds and an active flag), both evaluated from the same append-only
events using the scope budget's contributors/credits.  The reference
implementation adds additive tables, HTTP endpoints, a dashboard card, seed
data, SDK helpers, and contract tests.  See [GOALS_SLOS.md](GOALS_SLOS.md)
for the semantics, API, data model, and limits.

Quickstart:

```bash
cd impl
python3 seed.py          # 1 design-partner goal + 4 SLOs for 3 demo teams
python3 -m server.main   # http://127.0.0.1:8731
# open /dashboard -> "Goals & SLOs" card
```

API: `POST /v1/goals`, `GET /v1/goals?scope=...`, `POST /v1/slos`,
`GET /v1/slos?scope=...`, plus get/update and 404/422 errors.  The dashboard
has goal/SLO create forms, live lists, progress/burn, and status colors; the
Python SDK adds `create_goal`/`create_slo`/`goals`/`slos`/`goal`/`slo`.
The full reference suite is 25 tests
(`cd impl && python3 -m unittest discover -s tests -v`), and the app is
exercised through the sandbox app runner and the generated Ubuntu/macOS/
Windows matrix workflow.
