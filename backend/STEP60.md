# Step 60 — Governed Response Policy Learning

Step 60 converts post-execution outcome feedback into **evidence-backed governance recommendations**.

## What is new
- Descriptive feedback from Step 59 can generate `retain`, `observe`, or `review` recommendations.
- Recommendations require a minimum evidence threshold before being proposed.
- Operators can explicitly approve or reject a recommendation.
- Approval/rejection is persisted as governance evidence.
- **No recommendation automatically changes executable playbook policy.**
- Dashboard adds **Governed Response Policy Learning**.

## API
- `POST /api/response-learning/policy-recommendations/generate`
- `GET /api/response-learning/policy-recommendations`
- `GET /api/response-learning/policy-summary`
- `POST /api/response-learning/policy-recommendations/{recommendation_id}/decision`

## Test
```powershell
python test_step60.py
```
