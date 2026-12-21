# ROADMAP & ADOPTION PLAN

```mermaid
graph TD
  A[Open spec published] --> B[Emitters integrate]
  B --> C[Orgs see CC dashboards]
  C --> D[Budget gates become policy]
  D --> E[Vendors add CCL to win procurement]
  E --> F[Benchmarks become industry reference]
  F --> G[AI agents consume CC for consolidation]
  G --> A
```

## Phase 0 — Spec & seed (weeks 1-3)
- Publish v0.1 spec RFC, JSON schema, reference server (single-node SQLite), TS SDK.
- Write 3 emitters: Slack (context.switch, notification.*), Jira (handoff, search.friction), Zoom (meeting.minute).
- Produce the "Aha" dashboard on our own dev org to generate screenshots/story.

## Phase 1 — Design partners (weeks 4-10)
- 10 design partners (50-500 people). Free. Goal: each proves a >= 15% CC reduction on one flow.
- Instrument the objective layer: goals/SLOs, dashboard card, seed, SDK helpers; verify the design-partner goal/SLO with the sandbox app/matrix.
- Publish 3 before/after attribution case studies (A/B: meeting-minutes cap, tool consolidation, async default).
- Conformance CLI v0.

## Phase 2 — Ecosystem & credibility (weeks 11-20)
- Python + Go SDKs; conformance badge program.
- "CC-neutral / CC-certified" vendor badge; one major SaaS announces support.
- Open governance: RFC process, TSC with 3+ vendors, neutral foundation or steering group.

## Phase 3 — Force function (months 6-12)
- Budget gate enforced in at least 2 partner orgs as part of change-approval flow.
- Public aggregate benchmark index ("median CC per function") — becomes industry reference.
- AI agents begin querying CCL to recommend consolidation (creates flywheel: agents need the data, data needs the tools).

## Growth mechanics (why this compounds)
- Emitters need network: a tool's value rises when paired with other emitters' events (attribution).
- Buyers ask "does your tool support CCL?" -> vendors adopt to pass procurement.
- Gate turns CCL from reporting into control -> stickiness.
- Benchmarks make CCL the shared vocabulary; standardization becomes inevitable (VHS over Betamax via installed base, not superiority).

## Unpredictable-force bets
1. CC becomes a line in board decks alongside $ cost -> re-prices software spend.
2. Procurement RFPs add "CC impact" question -> vendors optimize for it.
3. AI agents use CC to autonomously consolidate tool sprawl -> CCL becomes input to automation, not just reporting.
4. Public benchmarks create a race-to-bottom on coordination cost -> new category of "flow-efficient" vendors.
