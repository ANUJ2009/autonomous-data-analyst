# Step 55 — Incident Lifecycle Automation

This step adds automatic incident resolve/reopen behavior driven by linked notification state,
plus a persistent lifecycle audit trail.

API:
- GET /api/incidents/{incident_id}/lifecycle
- POST /api/incidents/lifecycle/reconcile

Rules:
- all linked notifications resolved -> incident auto-resolves
- a new active linked notification -> resolved incident reopens
- every transition is recorded
