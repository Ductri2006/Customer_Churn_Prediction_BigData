# Batch retraining, quality gate and model registry

Labeled CSV ingestion performs deterministic **batch retraining**. It is not
online learning and never trains from predicted or pseudo labels.

Within each real `Churn` class, rows are sorted by a stable hash of
`seed + customerID`, then sliced into 56% training, 14% validation, 10%
promotion evaluation and 20% final test. Training fits the existing
`ColumnTransformer + LogisticRegression`; validation selects the threshold;
promotion evaluation alone drives the quality gate; final test is reporting
only.

Candidate artifacts are immutable under `models/versions/<modelVersion>/` and
retain metrics and the promotion report even when rejected. The append-only
registry stores completed events under `models/registry/events/`:

- `CANDIDATE_CREATED`
- `PROMOTED`
- `REJECTED`
- `ROLLED_BACK`

There is no mutable `active.json`. The active model is the model referenced by
the highest-generation completed `PROMOTED` or `ROLLED_BACK` event whose model
also has `_SUCCESS`. Rollback only appends an event; it does not retrain or
rewrite history.
