# Step 63 — Multi-Dataset Workspace

Adds a batch workspace for 2–8 uploaded CSV/Excel datasets. Files are stored in a managed local source workspace and registered in the persistent Source Registry. The relationship graph is built automatically to surface evidence-backed join keys and overlap/cardinality metadata.

Guardrail: the workspace never executes a join automatically. A relationship must be reviewed/selected before FusionService runs it.

API: `POST /api/fusion/workspace` (multipart field `files`, 2–8 files).
