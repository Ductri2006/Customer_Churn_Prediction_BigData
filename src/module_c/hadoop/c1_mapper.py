from __future__ import annotations

import json
import os
import sys

from src.common.constants import BATCH_REQUIRED_COLUMNS, FEATURE_COLUMNS
from src.common.model_artifact import load_model_artifact
from src.common.time_utils import utc_now_iso
from src.module_c.hadoop.streaming_common import (
    emit,
    parse_csv_record,
    required_env,
    write_error,
)
from src.module_c.jobs.jt_c1_batch_scoring.mapper import (
    attach_probability,
    prepare_row,
    rejected_record,
)


def main() -> int:
    model_path = required_env("MODEL_ARTIFACT")
    expected_model_version = os.environ.get("MODEL_VERSION") or None
    pipeline, metadata = load_model_artifact(
        __import__("pathlib").Path(model_path),
        expected_model_version=expected_model_version,
    )
    header = os.environ.get("BATCH_HEADER", ",".join(BATCH_REQUIRED_COLUMNS)).split(",")
    run_id = required_env("RUN_ID")
    processed_at = os.environ.get("PROCESSED_AT") or utc_now_iso()
    source_file = os.environ.get("SOURCE_FILE", "hdfs-batch")
    input_path = os.environ.get("INPUT_PATH", source_file)

    for row_number, line in enumerate(sys.stdin, start=1):
        row = None
        try:
            row = parse_csv_record(line, header)
            if row is None:
                continue
            emit("COUNTER|inputRows", 1)
            prepared, features = prepare_row(
                row,
                metadata=metadata,
                run_id=run_id,
                processed_at=processed_at,
                source_file=source_file,
                input_path=input_path,
                row_number=row_number,
            )
            import pandas as pd

            feature_frame = pd.DataFrame([features], columns=FEATURE_COLUMNS)
            probability = float(pipeline.predict_proba(feature_frame)[0, 1])
            scored = attach_probability(prepared, probability)
            scored["_rawRecord"] = json.dumps(
                row, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            emit(f"SCORED|{scored['customerID']}", scored)
        except Exception as exc:
            if row is None:
                emit("COUNTER|inputRows", 1)
                rejected = {
                    "runId": run_id,
                    "modelVersion": str(metadata["modelVersion"]),
                    "processedAt": processed_at,
                    "sourceFile": source_file,
                    "rowNumber": row_number,
                    "customerID": "",
                    "errorReason": str(exc),
                    "rawRecord": line.rstrip("\r\n"),
                }
            else:
                rejected = rejected_record(
                    row,
                    reason=str(exc),
                    run_id=run_id,
                    model_version=str(metadata["modelVersion"]),
                    processed_at=processed_at,
                    source_file=source_file,
                    row_number=row_number,
                )
            emit(f"REJECTED|{rejected['errorReason']}", rejected)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        write_error(f"JT-C1 mapper failed before completion: {exc}")
        raise
