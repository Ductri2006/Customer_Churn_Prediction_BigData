from pathlib import Path
import shutil
import subprocess
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = REPO_ROOT / "scripts" / "run_web.ps1"


class WebLauncherTests(unittest.TestCase):
    def _run_launcher(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        powershell = (
            shutil.which("powershell")
            or shutil.which("pwsh")
            or r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        )
        return subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(LAUNCHER),
                "-ModelPath",
                "missing.joblib",
                *arguments,
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_launcher_declares_required_contract(self) -> None:
        script = LAUNCHER.read_text(encoding="utf-8")
        expected_parameters = """param(
    [Parameter(Mandatory = $true)][string]$ModelPath,
    [string]$MongoUri = "mongodb://localhost:27017",
    [string]$Database = "customer_churn",
    [int]$Port = 5000
)"""

        self.assertIn(expected_parameters, script)
        for name in (
            "MODEL_PATH",
            "MONGO_URI",
            "MONGO_DATABASE",
            "PORT",
        ):
            self.assertIn(f"$env:{name}", script)
        self.assertIn("& $python -m src.serving.app", script)

    def test_missing_model_stops_before_flask_with_vietnamese_error(self) -> None:
        completed = self._run_launcher()
        output = completed.stdout + completed.stderr

        self.assertNotEqual(0, completed.returncode)
        self.assertIn("Không tìm thấy model", output)
        self.assertNotIn("Running on", output)

    def test_port_outside_valid_range_stops_before_model_loading(self) -> None:
        for value in ("0", "65536"):
            with self.subTest(value=value):
                completed = self._run_launcher("-Port", value)
                output = completed.stdout + completed.stderr

                self.assertNotEqual(0, completed.returncode)
                self.assertIn("Port phải từ 1 đến 65535", output)
                self.assertNotIn("Không tìm thấy model", output)


if __name__ == "__main__":
    unittest.main()
