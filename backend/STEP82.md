# Step 82 — Hybrid Gemini Ask Analyst

## What changed
- Added optional Gemini query interpretation in `app/gemini/hybrid_analyst.py`.
- Gemini receives the question and dataset schema only (column names and dtypes only), not the full dataset rows.
- Gemini must return a constrained JSON plan. Plans are checked against real dataset columns before execution.
- Python/Pandas performs all calculations. Gemini does not invent or calculate result values.
- Added deterministic quarterly segment decline analysis with an animated Plotly chart.
- Existing `/api/ask` route and frontend request/response contract are preserved.
- If the Gemini key is missing, Gemini is disabled, or the service fails, the existing `answer_complex_question` engine remains the fallback.

## Setup
1. From the `backend` folder, activate the existing virtual environment.
2. Install the added dependency: `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` from Google AI Studio.
4. Ensure `.env` is loaded by your launch environment. For PowerShell in the current terminal, run:
   `$env:GEMINI_API_KEY="YOUR_KEY"`
   `$env:GEMINI_ENABLED="true"`
   `$env:GEMINI_MODEL="gemini-3.8-flash"`
5. Start the app as usual: `uvicorn app.main:app --reload`.

## Test
Run from `backend`:
`python -m pytest test_step82_gemini_hybrid.py -q`

## Important
- Never commit `.env` or expose the key in frontend JavaScript.
- The `quarter_decline_by_segment` calculation compares each segment with its immediately preceding available quarter. For financial/fiscal calendars that differ from calendar quarters, fiscal-quarter handling should be added explicitly rather than assumed.
- Existing databases, uploaded datasets, run history and output folders are runtime data and are not included in this source ZIP.
