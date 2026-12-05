# Autonomous Data Analyst — Step 13

Step 13 adds **run-scoped conversation memory and follow-up intelligence**.

## What is new
- Persistent `conversation.jsonl` per analysis run.
- Follow-up questions can reuse the previous analytical context.
- `Why?` after a ranking explains the observed numerical gap without claiming causation.
- `What about the second best?` resolves the runner-up from the previous ranking.
- `Compare it with the second best.` compares the previous leader with the runner-up.
- `GET /api/history/{run_id}` returns the conversation history.
- Dashboard shows prior turns and quick follow-up chips.

## Run
```powershell
cd E:\autonomous-data-analyst-step1\backend
pip install -r requirements.txt
python test_step13.py
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/`.

### Example conversation
1. `Which product generated the highest revenue?`
2. `Why?`
3. `What about the second best?`
4. `Compare it with the second best.`

Memory is scoped to an analysis `run_id`; it does not mix one dataset's conversation with another.

## Step 14 — Report & Export

Each completed analysis run can now be exported as HTML, PDF, or JSON from the dashboard. Reports reuse the persisted evidence-backed analysis result; they do not rerun or invent calculations.

API examples:
- `/api/report/{run_id}?format=html`
- `/api/report/{run_id}?format=pdf`
- `/api/report/{run_id}?format=json`

## Step 15 — Dataset Intelligence & Safe Cleaning

The platform now diagnoses common data issues before analysis and separates conservative automatic fixes from business-sensitive review items.

New capabilities:
- missing-value diagnostics and treatment suggestions
- duplicate-row detection (never silently removed)
- whitespace and blank-string normalization
- numeric-looking text detection
- date-looking text detection
- category inconsistency detection
- negative-value and IQR outlier review flags
- conservative safe-cleaning preview
- downloadable safe-cleaned CSV
- cleaning diagnostics shown in the dashboard

Policy: missing-value imputation, duplicate removal, outlier removal and business-rule changes require review. Only representation/formatting fixes are automatic by default.


## Step 17
Semantic-driven autonomous planning is now enabled. The orchestrator selects analysis tasks from inferred business roles (KPI, product, geography, category, time, etc.) and records a semantic reason for each task.

## Step 28 — Source Registry

Persistent connector definitions are stored in `output/registry.db`. Use `/api/sources` to register reusable file, HTTP, or SQLite sources, then `/api/monitor/source-jobs` to attach them to autonomous monitoring. Raw secrets are not stored; HTTP header credentials may reference environment variable names through `headers_env`.

## Step 41 — Explainable Confidence
- Confidence is now decomposed into five observable dimensions: evidence strength, sample coverage, data quality, statistical strength, and source reliability.
- The UI shows a visual breakdown explaining why the confidence score was produced.
- Multi-step confidence remains conservative and is bounded by the weakest validated sub-answer while preserving the explainable dimension breakdown.


## Step 46 — Autonomous Cross-Source Routing
The **Run Cross-Source Auto** action now chooses direct two-source reasoning or multi-hop reasoning from the registered relationship graph. It scores evidence-backed paths, routes to the proven engine, and exposes the routing decision in the result.


Step 49 monitoring fix: the source field accepts a full CSV/Excel FILE path (not a directory). Invalid saved folder paths are automatically discarded.

## Step 50 — Autonomous Notification Center

Monitoring refreshes now create persistent in-app notifications from evidence-backed changes and newly detected alerts. Notifications survive application restarts and support acknowledge/resolve lifecycle actions. The monitoring path remains persistent; no repeated dataset upload is required for a configured source.

API:
- `GET /api/notifications`
- `POST /api/notifications/{notification_id}/acknowledge`
- `POST /api/notifications/{notification_id}/resolve`
