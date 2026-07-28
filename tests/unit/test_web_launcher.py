from pathlib import Path
import subprocess
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = REPO_ROOT / "scripts" / "run_web.ps1"


class WebLauncherTests(unittest.TestCase):
    def test_launcher_declares_required_contract(self) -> None:
        script = LAUNCHER.read_text(encoding="utf-8")
        expected_parameters = """param(
    [Parameter(Mandatory = $true)][string]$ModelPath,
    [string]$MongoUri = "mongodb://localhost:27017",
    [string]$Database = "customer_churn",
    [int]$Port = 5000,
    [int]$UploadMaxMb = 10,
    [int]$UploadMaxRows = 10000
)"""

        self.assertIn(expected_parameters, script)
        for name in (
            "MODEL_PATH",
            "MONGO_URI",
            "MONGO_DATABASE",
            "PORT",
            "UPLOAD_MAX_MB",
            "UPLOAD_MAX_ROWS",
            "WEB_ARTIFACT_ROOT",
        ):
            self.assertIn(f"$env:{name}", script)
        self.assertIn("& $python -m src.serving.app", script)

    def test_missing_model_stops_before_flask_with_vietnamese_error(self) -> None:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(LAUNCHER),
                "-ModelPath",
                "missing.joblib",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        output = completed.stdout + completed.stderr

        self.assertNotEqual(0, completed.returncode)
        self.assertIn("Không tìm thấy model", output)
        self.assertNotIn("Running on", output)


if __name__ == "__main__":
    unittest.main()
