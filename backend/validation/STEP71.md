# Step 71 — Real-World Dataset Validation

This step validates the production analysis pipeline against representative business-shaped datasets rather than the original sample dataset only.

## Validation matrix

| Dataset | Domain | Rows | Columns | Coverage |
|---|---|---:|---:|---|
| ecommerce.csv | E-commerce | 180 | 10 | KPI, product/category/region, time, discount |
| finance.csv | Finance | 220 | 9 | P&L, portfolio, asset class, return/fees |
| marketing.csv | Marketing | 160 | 9 | spend, leads, conversions, channel, revenue |
| operations.csv | Operations | 200 | 8 | warehouse, fulfillment, delays, cost |
| messy_ecommerce.csv | Data quality | 56 | 10 | whitespace, numeric text, missing, duplicates, negative value |
| large_ecommerce_5k.csv | Scale sanity | 5,000 | 10 | larger transaction dataset |
| ecommerce_sample.xlsx | Excel ingestion | 40 | 10 | XLSX input path |

## What is exercised

- Dataset profiling and quality checks
- Safe cleaning diagnostics and safety contract
- Business semantic inference
- Semantic-driven planning
- Anomaly detection
- Business-health calculation inputs
- Full end-to-end production analysis on e-commerce, finance and marketing
- CSV and XLSX ingestion
- 5,000-row scalability sanity check for core intelligence modules

## Run

From the backend directory:

```powershell
python validation\test_step71.py
```

The suite prints a PASS banner and writes compact evidence to `output/step71_validation/`.

The validation fixtures are synthetic but intentionally shaped like realistic business exports. They are designed to validate generalization without embedding any real person's or company's data.
