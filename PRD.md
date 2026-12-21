# PRD — Coordination Cost Ledger

## 1. Problem
Knowledge orgs measure cost in dollars, headcount, and tickets. They do NOT measure the cost they actually feel daily: friction. Consequences:
- AI "savings" of ~8 hrs/week get absorbed into meetings instead of value.
- Tool purchases are justified by feature lists, not by added toggle/context-switch load.
- Reorgs and hybrid mandates are argued from anecdote because the actual coordination cost of each model is invisible.
- Burnout is treated as wellness issue rather than measurable capacity overrun.

The unit to introduce: **Coordination Cost (CC)** — minutes of human attention consumed *by the act of coordinating*, not by primary work. Budget it like money. Spend it on purpose.

## 2. Target users
1. Engineering/product leaders who already complain "we have too many meetings" and want teeth.
2. Ops/platform teams running 50+ SaaS tools who need a pruning criterion.
3. Team leads who want a defensible "no" to new tools/initiatives.
4. AI product builders who need to prove their tool *reduces* CC (marketing + design north star).
5. Researchers/analysts who need a longitudinal dataset of work friction.

## 3. Goals / non-goals
Goals:
- Define an open, vendor-neutral event schema + budget semantics.
- Provide emitter SDKs (TS, Python, maybe Go) that any tool can integrate in <1 day.
- Provide a reference server + dashboard that ingests, budgets, alerts, and reports.
- Provide a goal/SLO objective layer: voluntary targets and standing ceilings with derived status, dashboard, seed, SDK helpers, and contract tests.
- Make CC measurable from event streams alone; no content capture required.
- Provide a "budget gate": any change request (new tool, policy tweak, AI rollout) includes predicted CC delta; gate passes if within budget or explicit override.

Non-goals:
- Surveillance/timetracking of individuals; content analysis of messages.
- A single vendor platform; CCL is a protocol first.
- Real-time psychological state inference; we measure behavior, not mind.

## 4. Value proposition
"Price the friction. Budget the noise. Fund the flow."

## 5. Core concepts
- Event: an immutable, append-only record of a coordination action or its cost (e.g. app.toggle, meeting.minute, decision.latency).
- Stream: per-team/project/subject ledger of events.
- Budget: an allowed CC ceiling per window (day/week/sprint) for a scope, with thresholds.
- Goal/SLO: the objective layer over CC. A goal is a time-boxed target with an owner/period; an SLO is a standing ceiling with warning/critical thresholds. Both are evaluated from trailing windows, inheriting budget contributors/credits.
- Overrun: actual CC > budget; triggers alert and requires override for further cost-increasing actions.
- Savings: negative CC deltas attributed to a change; accumulates as "banked" value.
- Attribution: changes tag events so cost deltas can be credited/blamed to them (A/B, before/after).

## 6. Success criteria (acceptance)
- A new SaaS tool can emit its core cost events with <= 30 lines of SDK code.
- A team can set a CC budget and see overrun in <= 5 minutes of setup.
- Dashboard shows at least: weekly CC per scope, top cost contributors, decision-latency distribution, trend.
- Budget gate evaluates a proposed change's predicted CC delta and returns pass/fail + reason.
- A team can create a goal and/or SLO, see current/target/remaining/status/progress/burn, and update/archive/inactivate it; the dashboard and SDK expose the same evaluations; contract tests cover statuses/validation.
- Reference data is queryable by any tool via documented REST/GraphQL (open).
- Privacy review: no content captured; only structural metrics; opt-in granularity documented.
- Passes SPEC §9 validation/edge-case contract tests.

## 7. Differentiators
- Measures coordination, not productivity theater (hours/screens).
- Open protocol (anyone can emit) vs proprietary analytics.
- Budget primitive (gate) vs dashboards-only.
- Content-free by default (privacy + enterprise buy-in).
- Attribution to changes (A/B-ready), not just levels.

## 8. Risks
- Vendors won't emit if it makes them look bad -> mitigate via aggregate-only mode, anonymous benchmarks, certification program ("CC-neutral/Certified").
- Metric gaming (hide events) -> mitigate via budget-gate override audit, external attestations, sample verification.
- Objective-layer gaming (stop emitting to look efficient) -> same anomaly/gating controls; no evaluation history yet -> derived status from the event log; add audit/alerting before system-of-record use.
- Over-quantification of human nuance -> keep qualitative annotations, keep well-being qualitative signals.
- "Yet another" standard fatigue -> ship reference impl + immediate value (single-tool dashboard) to earn adoption before spec politics.

## 9. Naming / brand (tentative)
Working name: **FlowLedger** (CLI: `flowledger`). Tagline candidate: "Price the friction." Rebrand after first 10 design partners.
