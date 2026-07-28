ID_COLUMN = "customerID"
TARGET_COLUMN = "Churn"

# Thứ tự 21 cột đúng như file Telco gốc. Danh sách này khác FEATURE_COLUMNS:
# FEATURE_COLUMNS được Module B sắp theo nhóm numeric/categorical để huấn luyện.
RAW_COLUMNS = [
    "customerID",
    "gender",
    "SeniorCitizen",
    "Partner",
    "Dependents",
    "tenure",
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "Contract",
    "PaperlessBilling",
    "PaymentMethod",
    "MonthlyCharges",
    "TotalCharges",
    "Churn",
]

NUMERIC_COLUMNS = [
    "SeniorCitizen",
    "tenure",
    "MonthlyCharges",
    "TotalCharges",
]

CATEGORICAL_COLUMNS = [
    "gender",
    "Partner",
    "Dependents",
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "Contract",
    "PaperlessBilling",
    "PaymentMethod",
]

FEATURE_COLUMNS = NUMERIC_COLUMNS + CATEGORICAL_COLUMNS
TRAINING_COLUMNS = [ID_COLUMN] + FEATURE_COLUMNS + [TARGET_COLUMN]
BATCH_REQUIRED_COLUMNS = [ID_COLUMN] + FEATURE_COLUMNS

PREDICTION_DETAIL_COLUMNS = [
    "runId",
    "modelVersion",
    "processedAt",
    "sourceFile",
    "customerID",
    "probability",
    "prediction",
    "riskLevel",
    "actual",
    "Contract",
    "InternetService",
    "PaymentMethod",
    "tenure",
    "jobId",
    "inputPath",
    "featureSnapshot",
]

REJECTED_COLUMNS = [
    "runId",
    "modelVersion",
    "processedAt",
    "sourceFile",
    "rowNumber",
    "customerID",
    "errorReason",
    "rawRecord",
]

ARTIFACT_TYPE = "customer-churn-pipeline"
ARTIFACT_FORMAT_VERSION = 1

RISK_HIGH_THRESHOLD = 0.70
RISK_MEDIUM_THRESHOLD = 0.40
