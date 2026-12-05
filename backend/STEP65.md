# Step 65 — Fusion Integrity & Metric Provenance

Adds a provenance-aware integrity layer for multi-source fusion. It detects when a join changes the observed metric grain, identifies numeric business metrics at risk of duplication, classifies the risk, and recommends aggregating at the intended source grain before joining.

## What is new
- Metric-grain detection across fused join steps.
- Row multiplication impact reporting.
- Critical/warning classification for duplicated source metrics.
- Source and join provenance in the integrity report.
- Explicit recommendation against direct aggregation when the join changes grain.

API: `POST /api/fusion/integrity`

This layer is advisory and evidence-backed; it does not silently mutate data or execute external side effects.
