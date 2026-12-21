# ARCHITECTURE — Reference Implementation

## Shape
A small, composable, protocol-first system. Three deployable units:
1. **Ingest gateway** — auth, validation, rate limit, idempotency; append-only.
2. **Ledger core** — stream storage, budgets, aggregation, gate evaluation, attribution jobs.
3. **Lens (dashboard + gate UI)** — read-only-ish reporting, budget mgmt, override flow.

Offline-friendly: emitter SDKs buffer and retry; server can run single-node SQLite for 1-5 teams, Postgres + queue (NATS) for org scale. No Kafka required at v1.

```mermaid
flowchart LR
  subgraph Emitters
    E1[Tool A SDK]
    E2[Tool B SDK]
    E3[Agent/CI SDK]
  end
  E1 -->|batch POST| G[Ingest Gateway]
  E2 --> G
  E3 --> G
  G -->|validated events| L[(Ledger Core)]
  L --> DB[(Postgres/SQLite)]
  L --> AGG[Aggregator / Budget Engine]
  L --> JOB[Attribution Jobs]
  AGG --> API[Query + Gate API]
  JOB --> API
  API --> D[Lens Dashboard]
  API --> GATE[Budget Gate clients]
  API --> AGENTS[AI agents reasoning]
```

## Data model (core tables)
- `scopes` (id, parent_id, name path)
- `events` (id ULID PK, scope_id, subject_hash, timestamp, seq, kind, ma, attrs jsonb, emitter, trace jsonb, version)
- `budgets` (scope_id, window, ceiling_ma, thresholds jsonb, contributors, gate jsonb, valid_from)
- `aggregates` (scope_id, window_bucket, kind, ma_sum, count, distinct_subjects) — rollup materialized view
- `changes` (change_id, scope, predicted_delta, rationale, proposer, decided_at, status)
- `overrides` (change_id, approver_role, reason, at)
- `savings` (change_id, attributed_ma, evidence_ref, verified_by)
- `goals` (id GLD-####, scope_id, title, kind, target_ma, target_pct, baseline_ma, window, owner, lifecycle, start_at, end_at, note, contributors/credits JSON overrides, created_at)
- `slos` (id SLO-####, scope_id, name, metric, window, target_ma, warning_ma, critical_ma, contributors/credits JSON overrides, owner, severity, active, valid_from, note, created_at)

```mermaid
erDiagram
  scopes ||--o{ events : contains
  scopes ||--o{ budgets : budgets
  scopes ||--o{ aggregates : rollup
  scopes ||--o{ goals : has
  scopes ||--o{ slos : has
  changes ||--o{ events : trace
  changes ||--o{ overrides : may_have
  changes ||--o{ savings : may_have
```

## Compute pipeline
1. Ingest: schema validation → subject pseudonymization check → dedup by id → append.
2. Real-time: per (scope, window) CC accumulation; emit threshold webhooks.
3. Batch hourly: rollups; attribution (before/after window comparison per change_id with confidence intervals).
4. Daily: anomaly detection (CC spike > 2σ) + top contributor report.
5. Gate: synchronous evaluation; reads budget state + predicted delta; returns pass/fail; writes override audit.

## Privacy architecture
- Subject ids arrive pre-hashed by SDK using org salt; server rejects plaintext-looking subjects (regex heuristic + org config).
- Raw events retained only under opt-in Granular mode with TTL; Aggregate mode purges after 7 days.
- Small-cell suppression in dashboard (k>=5).
- All dashboard queries scoped by RBAC; every access audit-logged in Granular mode.

## Extensibility
- Extension kinds `x.*` accepted; no validation beyond envelope; community can prototype locally.
- Webhooks for threshold overrun, gate result, attribution ready.
- Plugin SDK for dashboard widgets (metric packs) — e.g. "meeting ROI pack".

## Tech choices (recommendation, not mandate)
- Server: Rust (axum) or Go (chi) for ingest; SQLite/Postgres.
- Aggregation: materialized views + background worker.
- SDK: TypeScript (browser+node), Python, Go; all share a JSON schema package.
- Dashboard: server-rendered + HTMX or small SPA; avoid heavy framework to keep self-host easy.

## Non-functional
- Ingest: 10k events/sec/node acceptable; batch up to 5k events.
- Query p95 < 500ms for standard reports.
- Self-host in < 10 minutes (docker compose).
- Offline emitter: SDK buffers 10k events, flushes on reconnect.
