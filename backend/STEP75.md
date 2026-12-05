# Step 75 — Top-Level Connected Data Hub

## Goal
Add a first-class **Your Data** area above the existing upload workflow so users can see both:
- Upload File
- Connect Data
- Connected Sources

This is an additive presentation layer. Existing upload, Source Registry, Connectors, Monitoring, Fusion, Agent, Governance, and analysis workflows are unchanged.

## What changed
- New top-level Data Hub card in `frontend/index.html`.
- `Upload File` shortcut scrolls to and opens the existing upload picker.
- `Connect Data` shortcut scrolls to the existing Sources & Fusion / Source Registry area.
- Connected sources are loaded from the existing `/api/sources` endpoint.
- Current selected upload is shown as `FILE READY`.
- Registered sources show type and status (`CONNECTED`, `ERROR`, or `SAVED`).
- Existing Source Registry refreshes the top Data Hub after save/test/enable actions.
- CSS is additive and mobile responsive.
- Existing Step 74 release contract remains green.

## Validation
Run:

```powershell
python test_step75.py
python test_step74.py
```

Expected:

```text
=== STEP 75 CONNECTED DATA HUB TEST: PASS ===
...
=== STEP 74 RELEASE REGRESSION & API CONTRACT TEST: PASS ===
```

## Real-world company dataset test plan
For the next connector validation, use the official **UCI Online Retail** dataset. UCI describes it as 541,909 transaction rows from a UK-based registered non-store online retailer selling gifts, with transaction/product/customer/country fields. It is a real business dataset and is licensed CC BY 4.0.

Source: https://uci-ics-mlr-prod.aws.uci.edu/dataset/352/online%2Bretail

Recommended test flow:
1. Download `Online Retail.xlsx` from UCI.
2. In the app, use **Connect Data** → Source Registry.
3. Register it as a reusable local-file source.
4. Test the connection.
5. Confirm it appears in **Connected Sources** at the top as `CONNECTED`.
6. Analyze the connected source without uploading it through the normal file uploader.
7. Verify provenance, history, monitoring, and fusion compatibility.

No production credentials are stored in the registry; SQL/API secrets continue to use environment-variable references.
