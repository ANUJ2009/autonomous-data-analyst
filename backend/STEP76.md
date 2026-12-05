# Step 76 — Registered Source Analyze + Real-World Connector Validation

## Goal
Continue Step 75 without replacing prior features. Add the missing end-to-end action for registered sources:
- Test a saved source.
- Analyze a saved source through the existing `run_full_analysis` pipeline.
- Surface Test + Analyze actions in both the Source Registry and top-level Data Hub.

## What changed
- Added `POST /api/sources/{source_id}/analyze`.
- The endpoint loads the registered connector, respects the enabled flag, starts reliability tracking, calls the existing `run_full_analysis`, and records the source provenance.
- No duplicate analysis engine was introduced.
- Added `Analyze` beside the existing `Test` action in Source Registry.
- Added `Test` + `Analyze` actions to each connected-source card in the top-level Data Hub.
- Added a 21-row sample fixture taken from the real UCI Online Retail dataset for deterministic local regression testing. The full official UCI dataset contains 541,909 rows and 8 business fields.

## Real-world dataset
Official dataset: UCI Machine Learning Repository, **Online Retail**, dataset ID 352.
It contains transactions from a UK-based registered non-store online retailer and is licensed CC BY 4.0.

Official source: https://archive.ics.uci.edu/dataset/352/online%2Bretail

The committed regression fixture is only a small sample for deterministic testing; it is not claimed to be the full 541,909-row download.

## Validation
Run:

```powershell
python test_step76.py
python test_step75.py
python test_step74.py
```

Expected Step 76 output:

```text
=== STEP 76 REAL-WORLD CONNECTED SOURCE TEST: PASS ===
UCI Online Retail sample connector: PASS (21 rows x 8 columns)
Registered source Test endpoint: PASS
Registered source Analyze endpoint: PASS
Existing autonomous analysis pipeline reused: PASS
Top Data Hub Test + Analyze actions: PASS
Previous functionality preserved: PASS
External side effects: NONE
```
