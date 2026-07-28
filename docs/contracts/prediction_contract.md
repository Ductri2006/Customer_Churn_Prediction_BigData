# Prediction contract — Module C

`prediction_detail.csv` contains one row per successfully scored customer:

| Group | Fields |
|---|---|
| Run/model | `runId`, `modelVersion`, `processedAt`, `sourceFile` |
| Identity/result | `customerID`, `probability`, `prediction`, `riskLevel` |
| Evaluation | `actual` (empty when the batch has no label) |
| Reporting snapshot | `Contract`, `InternetService`, `PaymentMethod`, `tenure` |
| Traceability | `jobId`, `inputPath`, `featureSnapshot` |

Rules:

- `probability` is in `[0, 1]`.
- `prediction` is `CHURN` when `probability >= artifact.threshold`; otherwise `STAY`.
- `riskLevel` is `HIGH` for probability `>= 0.70`, `MEDIUM` for `>= 0.40`, and `LOW` otherwise.
- Every output row has the same `runId` and `modelVersion`.
- Invalid rows go to `prediction_rejected.csv` with `errorReason`; they do not abort the batch.
- A missing required input column or an invalid model/schema version aborts before bulk scoring.
- `scoredRows = CHURN + STAY = HIGH + MEDIUM + LOW`.
