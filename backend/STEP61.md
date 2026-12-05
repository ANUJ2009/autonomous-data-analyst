# Step 61 — Production Reliability & Run Recovery

Adds persistent run lifecycle tracking, failure evidence, recoverable-run discovery, and safe retry support from the persisted dataset snapshot.

## API
- `GET /api/reliability/runs`
- `GET /api/reliability/recoverable`
- `GET /api/reliability/runs/{run_id}`
- `POST /api/reliability/retry/{run_id}`

A retry always creates a new run id and preserves the failed run as audit history.
