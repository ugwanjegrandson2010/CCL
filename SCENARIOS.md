# SCENARIOS — Real-Life Quantified Examples

Grounded on cited sources (Bloom et al. 2024 hybrid RCT; BCG 2026 AI survey; HBR/BetterCloud tool-sprawl; Microsoft Work Trend Index; PwC 2026).

## S1. Payments platform, 14 engineers, async-default pilot
Baseline (measured 2 weeks): 21,400 MA/week for the team; top contributors: context.switch 38%, meeting.minute 29%, notification.interrupted 16%, search.friction 12%, task.handoff 5%.
Change (CHG-1): async default + meeting-minutes cap 200 MA/seat/week + new Jira-Slack context switch reduction via unified search.
Predicted delta: -3,900 MA/week. Budget set: 17,500 MA/week with thresholds 0.7/0.85/1.0.
Expected outcome (BCG async-pilot analogues + Bloom): flow minutes + per engineer; decision latency from 4.2 days median to 1.1 days; attr attributed if 7+ days pre/post and CI excludes zero.
Risk: loneliness signal (burnout.signal markers) must be monitored; if > 2 std rise, override.

## S2. Tool consolidation at mid-size SaaS (220 employees, 101 SaaS apps)
Baseline tool-sprawl CC estimate: 1,200 toggles/day/person * 0.25 MA = 300 MA/day/person = 15,000 MA/day org capacity cost (per HBR 1,200 toggles/day).
Change (CHG-2): consolidate 14 overlapping tools to 3; deprecate 11; gate new tool requests.
Predicted per-person CC reduction: 40% of toggle MA. Gate outcome: only changes with predicted delta < available budget pass; override log shows security reasoning.
Metric of success: license spend down AND CC down; if CC not down, consolidation didn't reduce friction (roll back).

## S3. AI rollout ROI proof (marketing dept, 45 people)
Baseline: 45*8h available; AI saves 6h/week each (BCG 42% save >= 8h) but only 34% of orgs reimagine workflows (Deloitte).
Change (CHG-3): embed AI in end-to-end intake->draft->approve; tag saved hours to "banked savings" via saving.attributed.
Budget: keep meeting load flat (gate fails if AI adds > 5% CC). Attribution: banked MA converted to a tagged high-value task pool.
Failure mode to catch: meeting minutes creep up 20% after AI (unbanked savings) -> gate blocks further rollout until workflow redesign.

## S4. Hybrid mandate RCT-style evaluation (company, 800 employees)
Baseline CC by location mode collected 6 weeks. Change (CHG-4): 3 days office, policy enforced. Budget tied to team; decision.latency tracked pre/post.
Comparison: matched control scope (a subsidiary that didn't change). Attribution requires 7+ days pre/post and CI excluding zero. Null result is acceptable and publishable (avoids policy-by-anecdote).
Well-being: burnout.signal markers monitored; aggregate-only (k>=5).

## S5. Vendor procurement gate (enterprise, quarterly)
A vendor pitches a new collaboration tool. Procurement requires a CCL impact statement: predicted MA delta per 100 users, evidence (conformance level, benchmark). Gate evaluates against the requesting team's remaining CC budget. Override requires named manager + audit.
Expected: vendors with low CC impact and Level 2+ conformance win even at higher price; contracts include CC SLA.

## S6. CCL design-partner goal + SLO (payments platform, 14 engineers)

Goal: cut CC 15% versus the first week's baseline on the async-default pilot;
weekly window; owner payments platform; period today-7d through today+30d.
SLO: weekly CC ceiling 17,500 MA (warning 14,000, breach 17,500) for the
team, plus a tight growth alert (300/300/450) to exercise the warning/breach
states.  The dashboard shows the goal's current/target/remaining/progress and
the SLOs' burn/status; the budget gate evaluates proposed changes; attribution
runs after 7+ days pre/post with a confidence interval.  Expected: the goal
reaches achieved/at_risk as the pilot lands; the team SLO stays ok or warns;
cost-increasing changes outside the remaining budget need a manager override.
Failure modes: gaming by stopping events (volume/anomaly flags), clock skew
(server clock authoritative), small-team suppression (k>=5), and the absence
of evaluation history/alerts in the reference (use the API/dashboard; add an
append-only evaluation/alert table before system-of-record use).

## Failure scenarios to design against
- Gaming: a team stops emitting events to look efficient -> anomaly (volume drop vs headcount) flags "low confidence" in benchmark index; gate requires attestation.
- Partial outages: SDK buffers; at-least-once ingest means duplicate id reconciliation; test asserts no double-count in aggregates.
- Privacy incident: denylisted key 'message' in attrs -> 400; property test asserts rejection for 1000 fuzzed variants.
- Clock skew: events 2h future -> warn but accept; aggregate into correct server window; test asserts.
- Small team (4 people): k=5 suppression means no per-subject report; aggregate only; test asserts null not zero.
