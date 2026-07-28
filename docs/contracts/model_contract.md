# Model contract — Module B → Module C

Module B publishes two files in one model directory:

- `churn_pipeline.joblib`: a dictionary containing the fitted scikit-learn pipeline and immutable inference metadata.
- `model_manifest.json`: a JSON representation of the same metadata for inspection and validation without loading Python objects.

Required metadata:

- `artifactType = "customer-churn-pipeline"`
- `artifactFormatVersion = 1`
- `modelVersion`
- `threshold` in `[0, 1]`
- ordered `featureColumns`
- `numericColumns` and `categoricalColumns`
- `trainedAt` as an ISO-8601 UTC timestamp
- `trainingRunId`
- `metrics`
- `codeVersion`
- `libraryVersions`

The feature schema contains the 19 Telco input features. `customerID` is identity only and `Churn` is the optional label; neither is part of the feature matrix.

Module C must:

1. load the artifact once per scoring process;
2. validate the artifact type, format version, model version and feature schema before reading the batch;
3. call only `predict_proba`, never `fit` or `fit_transform`;
4. read the classification threshold from the artifact.
