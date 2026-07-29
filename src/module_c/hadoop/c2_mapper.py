from __future__ import annotations

import csv
import json
import os
import sys

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.common.model_artifact import load_model_artifact
from src.module_c.hadoop.streaming_common import emit, parse_csv_record, required_env
from src.module_c.jobs.jt_c2_classify_risk.mapper import classify_row


def main() -> int:
    _, metadata = load_model_artifact(
        __import__("pathlib").Path(required_env("MODEL_ARTIFACT")),
        expected_model_version=os.environ.get("MODEL_VERSION") or None,
    )
    header = os.environ.get(
        "DETAIL_HEADER", ",".join(PREDICTION_DETAIL_COLUMNS)
    ).split(",")
    run_id = required_env("RUN_ID")
    model_version = str(metadata["modelVersion"])
    threshold = float(metadata["threshold"])

    for line in sys.stdin:
        row = parse_csv_record(line, header)
        if row is None:
            continue
        detail = classify_row(
            row,
            threshold=threshold,
            run_id=run_id,
            model_version=model_version,
        )
        emit(f"RESULT|{detail['prediction']}", 1)
        emit(f"RISK|{detail['riskLevel']}", 1)
        emit(f"DETAIL|{detail['customerID']}", detail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
