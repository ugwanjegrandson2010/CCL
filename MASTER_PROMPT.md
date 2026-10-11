# MASTER PROMPT — Build Coordination Cost Ledger (reference implementation)

You are a senior staff engineer + product owner. Build the reference implementation of Coordination Cost Ledger v0.1 per the dossier in this repo (PRD.md, SPEC.md, ARCHITECTURE.md, SDK_SKETCH.md). Deliver a working, self-hostable system, not a plan.

## Output requirements
1. Working ingest gateway + ledger core + lens dashboard (docker compose up → usable).
2. TS SDK package with emit, gate, hashing, batching/offline.
3. Python SDK (parity on emit + hashing).
4. At least 2 real emitters (Slack-shaped and a generic HTTP webhook emitter that maps events).
5. SQL schema migrations + seed data + one-click demo (3 teams, 4 weeks of synthetic but realistic events).
- Tests: contract tests for ingest, budget math, gate, attribution; SPEC §9 validation/edge-case contract tests; e2e smoke.
7. Docs auto-generated from SPEC; README quickstart; `make demo` produces a populated instance.

## Architecture constraints
- Self-host in <= 10 min; SQLite default, Postgres via env.
- Hot path (ingest) must not block on aggregation; async worker.
- Privacy: no content fields ever accepted; envelope validation central; add a fuzz/property test rejecting unknown top-level fields and content-like fields.
- Budget gate synchronous p95 < 200ms.
- SDK buffers offline and retries; no data loss under transient failures in tests.

## Quality bar
- Lint + typecheck green; tests green; coverage >= 70% on ledger core.
- Document every endpoint (OpenAPI).
- Deterministic fixtures; CI reproducible.
- No TODOs left unresolved in release; track deltas in ROADMAP.md.

## Deliverables format
For each component produce: code + tests + short README. At the end, print a verification report: what runs, test counts, known limits. Do NOT claim success without real test output.

## Style
- Prefer boring, proven tech. Smallest surface area that satisfies SPEC.
- UI must follow EXPERIENCE.md (calm ledger aesthetic; paper/ink/vermillion; no gamification).
- Every PR-shaped change must include migration + test + doc.
- Keep commits meaningful; no "wip".

## First actions
1. Read this entire dossier.
2. Create repo skeleton matching ARCHITECTURE (infra/, server/, sdk/ts/, sdk/python/, emitters/, dashboard/, docs/).
3. Implement schema + ingest first; prove with contract tests.
4. Only then dashboard and SDK polish.

Do not stop until `make demo` runs end-to-end and tests pass; report actual output. If blocked, report the blocker precisely rather than faking.
