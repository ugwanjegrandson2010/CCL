# DISTINCTIVE EXPERIENCE — Feel & Look

CCL must feel like **accounting for attention**, not like a fitness tracker. Tone: calm, exact, slightly austere, never gamified. Think ledger book meets modern console, not Candy Crush.

## Visual identity
- **Palette**: paper (off-white #F6F2E8) + ink (near-black #111318) + a single accent: **vermillion** (#C93A2B) for overrun/attention. Secondary: sage (#6B7A60) for credits/savings. No purple/AI-gradients; avoid "AI slop" aesthetic.
- **Typography**: serif display for numbers/identity (e.g., "Fraunces" or "GT Sectra") + monospace for data and code (e.g., "JetBrains Mono"); sans (Inter) only for body/UI chrome. Numbers tabular.
- **Surfaces**: flat, bordered, ledger-like; hairline rules; no heavy shadows. Glassmorphism is *not* used (we measure what glassmorphism hides). Layering via ink weight, not blur.
- **Motion**: minimal; transitions <= 150ms; no springs except budget-overrun pulse (one animation total). Respect prefers-reduced-motion.
- **Empty states**: show methodology + next action (emit one event), never "no data" shrug.
- **Status language**: "within budget", "over budget by 340 MA", "budget locked — override required". Precise nouns; no emoji; no confetti.

## UX patterns (distinct)
- **Ledger view**: events as rows, running CC balance; drill into any row's provenance (emitter, scope, attr excerpt).
- **Budget dial**: a single circular-ish progress (semicircle) with threshold ticks; color shifts vermillion only at overrun.
- **Gate flow**: change proposal -> predicted delta -> budget state -> pass/fail/override, in 4 steps max.
- **Bad-news first**: top contributors (contributors to CC) listed descending; credits (savings) shown separately with attribution.
- **Consent panel**: first-run explains subject hashing; org salt ownership; what is/isn't stored.
- **Openness signal**: conformance badge + "spec link" visible; every chart has "method" tooltip.

## Copy / microcopy (distinct voice)
- Labels: "Meaningless transparency" over "analytics"; "friction", "flow", "overrun", "gate", "credit".
- Error copy: state the exact reason + next action ("rejected: subject must be hex; see SPEC §9").
- Never euphemize: "blocked" not "paused"; "overrun" not "warning".

## Distinct user journey (mermaid)
```mermaid
journey
  title First hour with CCL
  section Setup
    Install SDK: 4: Dev
    Emit first event: 5: Dev
    See it in Ledger: 4: Dev
  section Value
    Set a budget: 5: Lead
    Watch overrun: 3: Lead
    Run gate on a proposal: 5: Lead
  section Trust
    Read privacy page: 4: Security
    Run conformance: 5: Security
```

## Distinctiveness thesis
Most tools want attention. CCL taxes attention. Its UX must make spending attention *visible* the way FinOps made cloud spend visible — not prettier, more legible. The "look" is a ledger: exact, calm, refusing to entertain. That refusal is the brand.

## Anti-patterns (explicitly avoid)
- Engagement hooks, streaks, leaderboards, gamified scores, "productivity points".
- Trend arrows without method; single big KPI; confetti.
- Dark mode default (paper first; dark mode allowed as "night shift" but paper is identity).
- AI-generated blur/glassmorphism; calm design only where it serves attention recovery, not aesthetics.
