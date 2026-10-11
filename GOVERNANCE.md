# GOVERNANCE — Keeping It A Standard, Not A Product

## Neutrality
- Spec and reference impl maintained separately (different repos, different maintainers).
- No vendor branding inside the spec; trademarks limited to "FlowLedger" reference impl.
- TSC goal: 5 members max, rotating, at least 2 from non-core-vendor orgs.

## Change process
- All spec changes via RFC in `rfcs/` with motivation, compatibility, alternatives, migration.
- Core kind changes require: 2 adopters with production usage, maintainer review, deprecation notice period (90 days) for removals.
- Extension kinds `x.*` need zero approval; promotion needs RFC + 2 adopters + review.

## Privacy pledge (hard)
- Content fields are permanently out of scope. Any RFC introducing message/text content is auto-rejected.
- Subject handling documented; pseudonymization is norm, not option.
- Aggregation suppression (k>=5) is conformance-required, not optional.

## Certification
- Levels 1/2/3 as defined in SPEC.
- Badges verifiable via conformance CLI; results published to a public registry (opt-in).
- Certification expires annually; re-run required for major server versions.

## Anti-gaming safeguards
- Override audits public within org (at least to TSC for certified orgs).
- Suspiciously low event volumes relative to headcount -> flagged in benchmark index as "low confidence".
- Benchmarks only include orgs passing conformance + volume sanity.
