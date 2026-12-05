# Step 81 — Animated Charts & Premium Workspace Canvas

Step 81 builds on Step 80. It keeps the existing page shell, navigation, connectors, upload flow, analysis pipeline, reports, Ask Analyst behavior, and persistence unchanged.

## UI improvements
- Replaces the flat near-white canvas with layered lavender, blue, and soft-cyan ambient gradients.
- Gives cards, KPI tiles, upload zones, and chart panels a subtle tinted glass surface, refined borders, and deeper but restrained shadows.
- Improves chart panel framing and responsive sizing.
- Adds consistent chart typography, transparent paper backgrounds, softer plot surfaces, and refined hover labels.

## Animated charts
All three existing chart export paths now use `app.visualization.chart_export.write_animated_chart`:
- autonomous analysis charts
- Ask Analyst supporting charts
- entity intelligence charts

Plotly charts animate numeric traces into view on first render, use smooth transitions, and respect `prefers-reduced-motion`. Chart data and calculations are not modified by the animation layer.

## Files changed
- `app/visualization/chart_export.py` (new shared Plotly exporter)
- `app/orchestrator/orchestrator.py`
- `app/question/question_service.py`
- `app/entity/entity_qa.py`
- `frontend/static/style.css`
- `frontend/index.html` (cache-busting version only)

## Verification
- Python syntax compilation: required
- Existing Step 79 regression suite: required
- Existing Step 76 connected-source regression: required
- ZIP integrity: required
- Browser visual/animation verification: pending on user's machine

No database files or runtime user data are included in this package.
