# PRIOR ART & WHY IT MISSED THE PINNACLE

## What has been tried
| Prior class | Examples | What it measured | Why it stalled |
|---|---|---|---|
| Time tracking / screenshots | Hubstaff, Time Doctor, ActivTrak | minutes at keyboard/screen | Surveillance framing; gaming; measured effort not friction; eroded trust |
| Productivity analytics | Microsoft Viva Insights, RescueTime | app usage, focus hours | Vendor-locked; descriptive only; no budget/gate; content-adjacent privacy scares |
| Engineering metrics | DORA, SPACE | deploy freq, lead time | Team-aggregate only; no coordination-cost primitive; gaming via benchmark chasing |
| OKR/strategy tools | Lattice, Ally | goals, KR progress | Strategic layer, not operational friction; no cost primitive |
| Meeting analytics | Read.ai, Otter, Fireflies | talk time, sentiment | Content capture -> privacy/compliance blockers; vendor moat; noisy |
| FinOps / cloud cost | AWS Cost Explorer, Kubecost | infra $ | Narrow to cloud; succeeded because money is denominated; no equivalent for attention |
| SaaS management | Zylo, BetterCloud | license spend, usage | Spend-centric, not experience-centric; pruning happened but blind to UX load |
| Calm/flow tools | Freedom, Opal, Rize | individual focus sessions | Individual-only; no org ledger/budget; can't reallocate |

## Recurring failure modes
1. **Unit problem**: measured effort/usage, never *friction*. Without a unit like MA, no budget possible.
2. **Trust problem**: content capture or screen capture -> compliance/union/legal blocks adoption.
3. **Vendor gravity**: single-vendor data moats prevent ecosystem; no standard, no flywheel.
4. **No gate**: dashboards never changed spending/approval behavior (reporting != control).
5. **No attribution**: couldn't prove a change caused improvement -> no ROI story -> churn.
6. **Gaming surfaces**: metrics became targets; Goodhart's law undid them (e.g., DORA gaming).

## Lessons burned into CCL's design
- Money worked because everyone agreed on the unit ($). CCL's bet: minutes of attention (MA) as the agreed unit for coordination.
- FinOps won via open-ish standards + showback/chargeback + gates in change process. CCL copies the gate (budget check) and the showback.
- Privacy wins via content-free schema; FinOps didn't need content, CCL similarly doesn't.
- Conformance + open emitters defeat vendor gravity (like OpenTelemetry defeating proprietary APM moats).
- Attribution is the killer feature that prior analytics lacked; bake it in from v1.
- Goodhart mitigation: measure inputs that are costly to fake jointly (toggle + interruption + decision latency + search friction), and publish benchmarks with volume sanity + conformance gates.

## Why prior tools didn't reach pinnacle (example scenarios)
- A company bought Viva Insights; managers couldn't act beyond "send fewer emails" tips; no budget or gate; abandoned in 2 quarters.
- A team used RescueTime individual dashboards; aggregate privacy concerns blocked org rollout; no decision-attribution.
- FinOps succeeded in cloud but attention economy never got an equivalent; that gap is CCL's opening.
