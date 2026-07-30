from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from src.common.streaming_protocol import encode_record
from src.module_d.hadoop_publish import publish_d_report


class ModuleDHadoopPublishTest(unittest.TestCase):
    def test_publish_d_report_writes_json_and_success_marker(self) -> None:
        report = {
            "status": "SUCCESS",
            "runId": "d-publish",
            "modelVersion": "model-v1",
            "metrics": {},
        }
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "d1"
            result = publish_d_report(
                io.StringIO(encode_record("EVALUATION", report)),
                output,
                run_id="d-publish",
                model_version="model-v1",
                expected_tag="EVALUATION",
                filename="evaluation.json",
                job_id="JT-D1-d-publish",
            )

            self.assertEqual(result["runId"], "d-publish")
            self.assertTrue((output / "evaluation.json").exists())
            self.assertTrue((output / "manifest.json").exists())
            self.assertTrue((output / "_SUCCESS").exists())


if __name__ == "__main__":
    unittest.main()
