from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.module_b.hadoop.postprocess import publish_artifacts


REPOSITORY_ROOT = Path(__file__).parents[2]
FIXTURE = REPOSITORY_ROOT / "tests" / "fixtures" / "telco_small.csv"


def run_module(
    module: str,
    input_text: str,
    environment: dict[str, str],
) -> str:
    process_environment = os.environ.copy()
    process_environment.update(environment)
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
        raise AssertionError(completed.stderr)
    return completed.stdout


class ModuleBHadoopStreamingTest(unittest.TestCase):
    def test_training_artifact_is_emitted_by_hadoop_protocol(self) -> None:
        content = FIXTURE.read_text(encoding="utf-8")
        header = content.splitlines()[0]
        environment = {
            "TRAIN_HEADER": header,
            "TRAINING_RUN_ID": "hadoop-train-test",
            "MODEL_VERSION": "hadoop-model-test-v1",
            "EXECUTION_MODE": "HADOOP_STREAMING",
        }
        mapped = run_module(
            "src.module_b.hadoop.train_mapper",
            content,
            environment,
        )
        reduced = run_module(
            "src.module_b.hadoop.train_reducer",
            "".join(sorted(mapped.splitlines(keepends=True))),
            environment,
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tagged = root / "tagged.txt"
            tagged.write_text(reduced, encoding="utf-8")
            manifest = publish_artifacts(
                tagged,
                root / "model",
                model_version="hadoop-model-test-v1",
            )
            self.assertEqual("HADOOP_STREAMING", manifest["executionMode"])
            self.assertTrue((root / "model" / "_SUCCESS").exists())
            self.assertTrue((root / "model" / "churn_pipeline.joblib").exists())


if __name__ == "__main__":
    unittest.main()
