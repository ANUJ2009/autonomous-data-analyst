# Step 72 — Performance & Scale Validation

Purpose: validate that the production pipeline remains stable across multiple real-world domains and a larger 5,000-row dataset.

## Coverage
- E-commerce: 180 rows x 10 columns
- Finance: 220 rows x 9 columns
- Marketing: 160 rows x 9 columns
- Operations: 200 rows x 8 columns
- Large e-commerce: 5,000 rows x 10 columns

## Release gates
1. Every benchmark run completes without failed analysis tasks.
2. 5K-row end-to-end analysis completes in under 30 seconds on the validation machine.
3. 5K-row peak Python allocation remains under 256 MB.
4. The 5K run still produces insights and charts.

The benchmark measures wall-clock pipeline time and Python allocation peak using `tracemalloc`. It is a validation gate, not a universal hardware SLA.
