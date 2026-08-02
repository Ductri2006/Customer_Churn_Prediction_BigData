from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from src.storage.hdfs import HdfsStorage


class FakeHdfs:
    def __init__(self) -> None:
        self.paths: set[str] = set()
        self.commands: list[list[str]] = []

    def __call__(self, args, *, input=None, capture_output=True, check=True):
        self.commands.append(args)
        command = args[2]
        values = args[3:]
        returncode = 0
        stdout = b""
        if command == "-test":
            returncode = 0 if values[-1] in self.paths else 1
        elif command == "-mkdir":
            self.paths.add(values[-1])
        elif command == "-put":
            self.paths.add(values[-1])
        elif command == "-touchz":
            self.paths.add(values[-1])
        elif command == "-mv":
            source, target = values[-2:]
            moved = {target + path[len(source):] for path in self.paths if path == source or path.startswith(source + "/")}
            self.paths = {path for path in self.paths if path != source and not path.startswith(source + "/")}
            self.paths |= moved
        elif command == "-rm":
            target = values[-1]
            self.paths = {path for path in self.paths if path != target and not path.startswith(target + "/")}
        elif command == "-cat":
            stdout = b"content"
        completed = subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=b"")
        if check and returncode:
            raise subprocess.CalledProcessError(returncode, args)
        return completed


class HdfsStorageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeHdfs()
        self.storage = HdfsStorage("/customer-churn", runner=self.fake)

    def test_locations_remain_hdfs_uris_not_local_paths(self) -> None:
        location = self.storage.join(self.storage.root, "runs", "run-1")
        self.assertEqual(location.logical_path, "runs/run-1")
        self.assertEqual(location.uri, "hdfs:///customer-churn/runs/run-1")
        with self.assertRaisesRegex(ValueError, "escapes"):
            self.storage.location("../outside")

    def test_staging_success_publish_and_cleanup_use_hdfs_cli(self) -> None:
        staging = self.storage.create_staging("runs", prefix=".job-")
        (staging.local_path / "result.txt").write_text("ok", encoding="utf-8")
        self.storage.mark_success(staging)
        published = self.storage.publish(staging, "runs/run-1")
        self.assertEqual(published.uri, "hdfs:///customer-churn/runs/run-1")
        self.assertIn("/customer-churn/runs/run-1/_SUCCESS", self.fake.paths)
        self.assertFalse(staging.local_path.exists())
        command_names = [command[2] for command in self.fake.commands]
        self.assertIn("-put", command_names)
        self.assertIn("-mv", command_names)

    def test_fail_if_exists_preserves_immutable_destination(self) -> None:
        staging = self.storage.create_staging("runs", prefix=".job-")
        self.storage.mark_success(staging)
        self.fake.paths.add("/customer-churn/runs/run-1")
        with self.assertRaises(FileExistsError):
            self.storage.publish(staging, "runs/run-1")
        self.storage.cleanup(staging)


if __name__ == "__main__":
    unittest.main()
