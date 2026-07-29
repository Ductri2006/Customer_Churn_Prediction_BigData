from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
from pathlib import Path

from src.module_b.training.train import train_model


ARTIFACT_FILES = (
    "churn_pipeline.joblib",
    "model_manifest.json",
    "metrics.json",
    "_SUCCESS",
)


def main() -> int:
    header = os.environ["TRAIN_HEADER"]
    training_run_id = os.environ["TRAINING_RUN_ID"]
    model_version = os.environ["MODEL_VERSION"]

    with tempfile.TemporaryDirectory(prefix="module-b-hadoop-") as temporary:
        root = Path(temporary)
        training_csv = root / "train.csv"
        model_dir = root / "model"
        row_count = 0
        with training_csv.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(header + "\n")
            for line in sys.stdin:
                key, separator, raw_value = line.rstrip("\r\n").partition("\t")
                if not separator or key != "TRAIN":
                    raise ValueError("Module B reducer received an invalid record")
                handle.write(str(json.loads(raw_value)) + "\n")
                row_count += 1
        if row_count == 0:
            raise ValueError("Module B Hadoop input contains no training rows")

        train_model(
            training_csv,
            model_dir,
            training_run_id=training_run_id,
            model_version=model_version,
        )
        for filename in ARTIFACT_FILES:
            path = model_dir / filename
            payload = {
                "filename": filename,
                "contentBase64": base64.b64encode(path.read_bytes()).decode("ascii"),
            }
            sys.stdout.write(
                f"ARTIFACT|{filename}\t"
                + json.dumps(payload, separators=(",", ":"))
                + "\n"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
