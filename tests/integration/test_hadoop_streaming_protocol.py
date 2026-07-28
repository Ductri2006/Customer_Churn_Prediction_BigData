from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from src.module_b.training.train import train_model
from src.module_c.hadoop.postprocess import (
    postprocess_c1,
    postprocess_c2,
    postprocess_c3,
)


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"
REPOSITORY_ROOT = Path(__file__).parents[2]


def _run_module(
    module: str,
    input_text: str,
    *,
    environment: dict[str, str] | None = None,
) -> str:
    process_environment = os.environ.copy()
    process_environment.update(environment or {})
    process_environment["OPENBLAS_NUM_THREADS"] = "1"
    process_environment["OMP_NUM_THREADS"] = "1"
    process_environment["MKL_NUM_THREADS"] = "1"
    completed = subprocess.run(
        [sys.executable, "-m", module],
        input=input_text,
        text=True,
        capture_output=True,
        cwd=REPOSITORY_ROOT,
        env=process_environment,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"{module} failed with exit {completed.returncode}:\n{completed.stderr}"
        )
    return completed.stdout


def _shuffle(text: str) -> str:
    return "".join(sorted(line for line in text.splitlines(keepends=True) if line.strip()))


class HadoopStreamingProtocolIntegrationTest(unittest.TestCase):
    def test_c1_c2_c3_streaming_protocol_reconciles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model_dir = root / "model"
            manifest = train_model(
                FIXTURE,
                model_dir,
                training_run_id="train-hadoop-test",
                model_version="model-hadoop-test-v1",
            )
            header = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
            common_environment = {
                "MODEL_ARTIFACT": str(model_dir / "churn_pipeline.joblib"),
                "MODEL_VERSION": "model-hadoop-test-v1",
                "RUN_ID": "batch-hadoop-test",
                "PROCESSED_AT": "2026-01-01T00:00:00+00:00",
            }

            c1_mapped = _run_module(
                "src.module_c.hadoop.c1_mapper",
                FIXTURE.read_text(encoding="utf-8"),
                environment={
                    **common_environment,
                    "BATCH_HEADER": header,
                    "INPUT_PATH": "/module-a/test/test.csv",
                    "SOURCE_FILE": "test.csv",
                },
            )
            c1_reduced = _run_module(
                "src.module_c.hadoop.c1_reducer",
                _shuffle(c1_mapped),
            )
            c1_tagged = root / "c1-tagged.txt"
            c1_tagged.write_text(c1_reduced, encoding="utf-8")
            c1_output = root / "c1"
            c1_manifest = postprocess_c1(
                c1_tagged,
                c1_output,
                run_id="batch-hadoop-test",
                model_version="model-hadoop-test-v1",
                threshold=float(manifest["threshold"]),
                input_path="/module-a/test/test.csv",
                model_path="/models/model-hadoop-test-v1/churn_pipeline.joblib",
            )

            c2_mapped = _run_module(
                "src.module_c.hadoop.c2_mapper",
                (c1_output / "scored_detail.csv").read_text(encoding="utf-8"),
                environment={
                    **common_environment,
                    "DETAIL_HEADER": (
                        c1_output / "scored_detail.csv"
                    ).read_text(encoding="utf-8").splitlines()[0],
                },
            )
            c2_combined = _run_module(
                "src.module_c.hadoop.c2_combiner",
                _shuffle(c2_mapped),
            )
            c2_reduced = _run_module(
                "src.module_c.hadoop.c2_reducer",
                _shuffle(c2_combined),
            )
            c2_tagged = root / "c2-tagged.txt"
            c2_tagged.write_text(c2_reduced, encoding="utf-8")
            c2_output = root / "c2"
            c2_manifest = postprocess_c2(
                c2_tagged,
                c2_output,
                run_id="batch-hadoop-test",
                model_version="model-hadoop-test-v1",
                threshold=float(manifest["threshold"]),
            )

            c3_mapped = _run_module(
                "src.module_c.hadoop.c3_mapper",
                (c1_output / "manifest.ndjson").read_text(encoding="utf-8")
                + (c2_output / "manifest.ndjson").read_text(encoding="utf-8"),
            )
            c3_reduced = _run_module(
                "src.module_c.hadoop.c3_reducer",
                _shuffle(c3_mapped),
            )
            c3_tagged = root / "c3-tagged.txt"
            c3_tagged.write_text(c3_reduced, encoding="utf-8")
            summary = postprocess_c3(
                c3_tagged,
                root / "c3",
                run_id="batch-hadoop-test",
            )

            self.assertEqual(
                summary["totals"]["inputRows"],
                summary["totals"]["scoredRows"] + summary["totals"]["rejectedRows"],
            )
            self.assertEqual(c1_manifest["scoredRows"], c2_manifest["scoredRows"])
            self.assertEqual(
                summary["totals"]["scoredRows"],
                sum(summary["classificationCounts"].values()),
            )
            self.assertEqual(
                summary["totals"]["scoredRows"],
                sum(summary["riskCounts"].values()),
            )


if __name__ == "__main__":
    unittest.main()
