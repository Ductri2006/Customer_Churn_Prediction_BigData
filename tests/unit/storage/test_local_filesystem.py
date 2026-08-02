from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.storage.local_filesystem import LocalFilesystemStorage
from src.storage.base import PublishPolicy
from tests.unit.storage.test_storage_contract import StorageContractMixin


class LocalFilesystemStorageTest(StorageContractMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.storage = LocalFilesystemStorage(self.root)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_backend_identifies_single_machine_local_storage(self) -> None:
        self.assertEqual(self.storage.backend_name, "local-filesystem")
        self.assertEqual(self.storage.root.backend_name, "local-filesystem")
        self.assertEqual(self.storage.root.logical_path, "")
        self.assertEqual(self.storage.root.uri, str(self.root))

    def test_symlink_escape_is_rejected(self) -> None:
        outside = self.root.parent / "outside-symlink-target"
        outside.mkdir(exist_ok=True)
        link = self.root / "outside-link"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"Symlink creation is unavailable: {exc}")

        with self.assertRaisesRegex(Exception, "escapes configured root"):
            self.storage.location("outside-link/file.txt")

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_junction_escape_is_rejected(self) -> None:
        outside = self.root.parent / "outside-junction-target"
        outside.mkdir(exist_ok=True)
        junction = self.root / "outside-junction"
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        if powershell is None:
            self.skipTest("PowerShell is unavailable")
        completed = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-Command",
                (
                    "New-Item -ItemType Junction "
                    f"-Path '{junction}' -Target '{outside}' | Out-Null"
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            self.skipTest(f"Junction creation is unavailable: {completed.stderr}")

        with self.assertRaisesRegex(Exception, "escapes configured root"):
            self.storage.location("outside-junction/file.txt")

    def test_failed_legacy_replace_restores_previous_output(self) -> None:
        self.storage.write_text("models/current/old.txt", "old")
        old_success = self.root / "models" / "current" / "_SUCCESS"
        old_success.write_bytes(b"")
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)

        real_replace = os.replace
        calls = 0

        def fail_new_publish(source: object, destination: object) -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("simulated replacement failure")
            real_replace(source, destination)

        with patch("src.storage.local_filesystem.os.replace", fail_new_publish):
            with self.assertRaisesRegex(OSError, "simulated replacement failure"):
                self.storage.publish(
                    staging,
                    "models/current",
                    policy=PublishPolicy.LEGACY_REPLACE,
                )

        self.assertEqual(
            self.storage.read_text("models/current/old.txt"),
            "old",
        )
        self.assertTrue(self.storage.exists("models/current/_SUCCESS"))
        self.assertFalse(self.storage.exists("models/current/new.txt"))
        self.storage.cleanup(staging)

    def test_legacy_replace_publishes_when_destination_is_absent(self) -> None:
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)

        published = self.storage.publish(
            staging,
            "models/current",
            policy=PublishPolicy.LEGACY_REPLACE,
        )

        self.assertEqual(published.uri, str(self.root / "models" / "current"))
        self.assertEqual(self.storage.read_text("models/current/new.txt"), "new")
        self.assertTrue(self.storage.exists("models/current/_SUCCESS"))

    def test_legacy_replace_keeps_final_when_backup_move_fails(self) -> None:
        self.storage.write_text("models/current/old.txt", "old")
        (self.root / "models" / "current" / "_SUCCESS").write_bytes(b"")
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)

        with patch(
            "src.storage.local_filesystem.os.replace",
            side_effect=OSError("simulated backup move failure"),
        ):
            with self.assertRaisesRegex(OSError, "backup move failure"):
                self.storage.publish(
                    staging,
                    "models/current",
                    policy=PublishPolicy.LEGACY_REPLACE,
                )

        self.assertEqual(self.storage.read_text("models/current/old.txt"), "old")
        self.assertTrue(self.storage.exists("models/current/_SUCCESS"))
        self.assertTrue(staging.local_path.exists())
        self.storage.cleanup(staging)

    def test_legacy_replace_does_not_overwrite_existing_backup(self) -> None:
        self.storage.write_text("models/current/old.txt", "old")
        (self.root / "models" / "current" / "_SUCCESS").write_bytes(b"")
        collision = self.root / "models" / ".current.collision.backup"
        collision.mkdir(parents=True)
        (collision / "recovery.txt").write_text("keep", encoding="utf-8")
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)

        generated = [
            SimpleNamespace(hex="collision"),
            SimpleNamespace(hex="unused"),
        ]
        with patch(
            "src.storage.local_filesystem.uuid.uuid4",
            side_effect=generated,
        ):
            self.storage.publish(
                staging,
                "models/current",
                policy=PublishPolicy.LEGACY_REPLACE,
            )

        self.assertEqual(
            (collision / "recovery.txt").read_text(encoding="utf-8"),
            "keep",
        )
        self.assertEqual(self.storage.read_text("models/current/new.txt"), "new")

    def test_restore_failure_reports_and_preserves_recovery_backup(self) -> None:
        self.storage.write_text("models/current/old.txt", "old")
        (self.root / "models" / "current" / "_SUCCESS").write_bytes(b"")
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)
        real_replace = os.replace
        calls = 0

        def fail_publish_and_restore(source: object, destination: object) -> None:
            nonlocal calls
            calls += 1
            if calls in {2, 3}:
                raise OSError(f"simulated replace failure {calls}")
            real_replace(source, destination)

        with patch("src.storage.local_filesystem.os.replace", fail_publish_and_restore):
            with self.assertRaisesRegex(
                Exception,
                r"recovery location: .*\.backup",
            ) as raised:
                self.storage.publish(
                    staging,
                    "models/current",
                    policy=PublishPolicy.LEGACY_REPLACE,
                )

        recovery_path = Path(str(raised.exception).split("recovery location: ", 1)[1])
        self.assertTrue(recovery_path.is_dir())
        self.assertEqual(
            (recovery_path / "old.txt").read_text(encoding="utf-8"),
            "old",
        )
        self.assertFalse((self.root / "models" / "current").exists())
        self.assertTrue(staging.local_path.exists())
        self.storage.cleanup(staging)
        self.storage.cleanup(str(recovery_path))

    def test_backup_cleanup_failure_warns_after_successful_replace(self) -> None:
        self.storage.write_text("models/current/old.txt", "old")
        (self.root / "models" / "current" / "_SUCCESS").write_bytes(b"")
        staging = self.storage.create_staging("models", prefix=".model-")
        (staging.local_path / "new.txt").write_text("new", encoding="utf-8")
        self.storage.mark_success(staging)

        with patch.object(
            self.storage,
            "_remove_path",
            side_effect=OSError("simulated backup cleanup failure"),
        ):
            with self.assertLogs("src.storage.local_filesystem", level="WARNING") as logs:
                published = self.storage.publish(
                    staging,
                    "models/current",
                    policy=PublishPolicy.LEGACY_REPLACE,
                )

        self.assertEqual(published.uri, str(self.root / "models" / "current"))
        self.assertEqual(self.storage.read_text("models/current/new.txt"), "new")
        self.assertTrue(self.storage.exists("models/current/_SUCCESS"))
        self.assertIn("could not remove backup", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
