from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).parents[2]


class LegacyHadoopEntrypointsTest(unittest.TestCase):
    def test_python_publish_entrypoints_keep_their_cli(self) -> None:
        entrypoints = (
            ("src.module_a.hadoop_publish", ()),
            ("src.module_b.hadoop.postprocess", ()),
            ("src.module_c.hadoop.postprocess", ("c1",)),
            ("src.module_d.hadoop_publish", ()),
        )
        for module, arguments in entrypoints:
            with self.subTest(module=module):
                completed = subprocess.run(
                    [sys.executable, "-m", module, *arguments, "--help"],
                    cwd=REPOSITORY_ROOT,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn("--output-dir", completed.stdout)

    def test_powershell_launchers_keep_hdfs_arguments(self) -> None:
        expectations = {
            "run_module_a.ps1": ("InputCsv", "RunId", "HdfsRoot", "TestPercentage"),
            "run_module_bc.ps1": (
                "RunId",
                "TrainingRunId",
                "ModelVersion",
                "HdfsRoot",
            ),
            "run_module_d.ps1": ("InputHdfs", "RunId", "ModelVersion", "HdfsRoot"),
        }
        for filename, parameters in expectations.items():
            with self.subTest(filename=filename):
                content = (
                    REPOSITORY_ROOT / "scripts" / "hadoop" / filename
                ).read_text(encoding="utf-8")
                for parameter in parameters:
                    self.assertIn(f"${parameter}", content)
                self.assertIn('"--hdfs-root"', content)


if __name__ == "__main__":
    unittest.main()
