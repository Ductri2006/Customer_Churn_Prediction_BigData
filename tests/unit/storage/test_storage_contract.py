from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

import src.storage.base as storage_base


class BackendNeutralLocationTest(unittest.TestCase):
    def test_non_local_uri_is_not_coerced_to_pathlib_path(self) -> None:
        self.assertTrue(hasattr(storage_base, "StorageLocation"))
        location = storage_base.StorageLocation(
            backend_name="hdfs",
            logical_path="customer-churn/run-001",
            uri="hdfs://namenode:8020/customer-churn/run-001",
        )

        self.assertEqual(
            location.uri,
            "hdfs://namenode:8020/customer-churn/run-001",
        )
        self.assertNotIsInstance(location.uri, Path)
        self.assertEqual(str(location), location.uri)

    def test_fake_non_local_backend_can_return_hdfs_location(self) -> None:
        class FakeHdfsBackend(storage_base.StorageBackend):
            @property
            def backend_name(self) -> str:
                return "hdfs"

            @property
            def root(self) -> storage_base.StorageLocation:
                return self.location("")

            def location(self, path: Any) -> storage_base.StorageLocation:
                logical = str(path).strip("/")
                return storage_base.StorageLocation(
                    backend_name="hdfs",
                    logical_path=logical,
                    uri=f"hdfs://namenode:8020/{logical}",
                )

            def join(self, base: Any, *parts: str) -> storage_base.StorageLocation:
                prefix = self.location(base).logical_path
                return self.location("/".join((prefix, *parts)))

            def exists(self, path: Any) -> bool:
                raise NotImplementedError

            def read_bytes(self, path: Any) -> bytes:
                raise NotImplementedError

            def read_text(self, path: Any, *, encoding: str = "utf-8") -> str:
                raise NotImplementedError

            def write_bytes(self, path: Any, data: bytes, **kwargs: Any) -> Any:
                raise NotImplementedError

            def write_text(self, path: Any, data: str, **kwargs: Any) -> Any:
                raise NotImplementedError

            def create_staging(self, parent: Any, **kwargs: Any) -> Any:
                raise NotImplementedError

            def mark_success(self, staging: Any, **kwargs: Any) -> Any:
                raise NotImplementedError

            def publish(self, staging: Any, destination: Any, **kwargs: Any) -> Any:
                raise NotImplementedError

            def cleanup(self, target: Any) -> None:
                raise NotImplementedError

        location = FakeHdfsBackend().location("customer-churn/run-001")

        self.assertEqual(
            location.uri,
            "hdfs://namenode:8020/customer-churn/run-001",
        )
        self.assertNotIsInstance(location.uri, Path)


class StorageContractMixin:
    storage: storage_base.StorageBackend
    root: Path

    def test_write_read_and_exists(self) -> None:
        self.storage.write_text("incoming/sample.txt", "hello", encoding="utf-8")

        self.assertTrue(self.storage.exists("incoming/sample.txt"))
        self.assertEqual(
            self.storage.read_text("incoming/sample.txt", encoding="utf-8"),
            "hello",
        )

    def test_write_is_fail_if_exists_by_default(self) -> None:
        self.storage.write_bytes("incoming/sample.bin", b"first")

        with self.assertRaises(FileExistsError):
            self.storage.write_bytes("incoming/sample.bin", b"second")

        self.assertEqual(self.storage.read_bytes("incoming/sample.bin"), b"first")

    def test_path_traversal_is_rejected(self) -> None:
        with self.assertRaises(storage_base.StoragePathError):
            self.storage.write_text("../outside.txt", "blocked")

        self.assertFalse((self.root.parent / "outside.txt").exists())

    def test_staging_must_exist(self) -> None:
        missing = storage_base.StagingArea(
            location=self.storage.location("runs/missing.staging"),
            local_path=self.root / "runs" / "missing.staging",
        )

        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            self.storage.publish(missing, "runs/run-001")

    def test_staging_must_be_a_directory(self) -> None:
        path = self.root / "runs" / "stage-file"
        path.parent.mkdir(parents=True)
        path.write_text("not a directory", encoding="utf-8")
        staging = storage_base.StagingArea(
            location=self.storage.location("runs/stage-file"),
            local_path=path,
        )

        with self.assertRaisesRegex(NotADirectoryError, "not a directory"):
            self.storage.publish(staging, "runs/run-001")

    def test_publish_requires_success_marker(self) -> None:
        staging = self.storage.create_staging(
            "runs",
            prefix=".run-",
            suffix=".staging",
        )
        (staging.local_path / "result.txt").write_text("complete", encoding="utf-8")

        with self.assertRaises(storage_base.StoragePublishError):
            self.storage.publish(staging, "runs/run-001")

        self.assertFalse(self.storage.exists("runs/run-001"))
        self.assertTrue(staging.local_path.exists())

    def test_success_marker_must_be_a_file(self) -> None:
        staging = self.storage.create_staging("runs", prefix=".run-")
        (staging.local_path / "_SUCCESS").mkdir()

        with self.assertRaisesRegex(storage_base.StoragePublishError, "not a file"):
            self.storage.publish(staging, "runs/run-001")

    def test_success_marker_must_be_inside_staging(self) -> None:
        staging = self.storage.create_staging("runs", prefix=".run-")
        outside = self.root / "outside-success"
        outside.write_bytes(b"")

        with self.assertRaisesRegex(
            storage_base.StoragePublishError,
            "inside the staging directory",
        ):
            self.storage.publish(
                staging,
                "runs/run-001",
                success_marker=str(outside),
            )

    def test_successful_publish_moves_complete_staging_directory(self) -> None:
        staging = self.storage.create_staging(
            "runs",
            prefix=".run-",
            suffix=".staging",
        )
        (staging.local_path / "result.txt").write_text("complete", encoding="utf-8")
        self.storage.mark_success(staging)

        destination = self.storage.publish(staging, "runs/run-001")

        self.assertFalse(staging.local_path.exists())
        self.assertEqual(destination.logical_path, "runs/run-001")
        self.assertEqual(destination.uri, str(self.root / "runs" / "run-001"))
        self.assertEqual(
            self.storage.read_text("runs/run-001/result.txt"),
            "complete",
        )
        self.assertTrue(self.storage.exists("runs/run-001/_SUCCESS"))

    def test_publish_does_not_overwrite_existing_destination_by_default(self) -> None:
        self.storage.write_text("runs/run-001/existing.txt", "keep")
        staging = self.storage.create_staging("runs", prefix=".run-")
        self.storage.mark_success(staging)

        with self.assertRaises(FileExistsError):
            self.storage.publish(staging, "runs/run-001")

        self.assertEqual(
            self.storage.read_text("runs/run-001/existing.txt"),
            "keep",
        )
        self.assertTrue(staging.local_path.exists())

    def test_destination_outside_root_is_rejected(self) -> None:
        staging = self.storage.create_staging("runs", prefix=".run-")
        self.storage.mark_success(staging)

        with self.assertRaises(storage_base.StoragePathError):
            self.storage.publish(staging, self.root.parent / "outside-run")

    def test_cleanup_is_idempotent_and_does_not_touch_other_staging(self) -> None:
        first = self.storage.create_staging("runs", prefix=".first-")
        second = self.storage.create_staging("runs", prefix=".second-")

        self.storage.cleanup(first)
        self.storage.cleanup(first)

        self.assertFalse(first.local_path.exists())
        self.assertTrue(second.local_path.exists())
        self.storage.cleanup(second)
