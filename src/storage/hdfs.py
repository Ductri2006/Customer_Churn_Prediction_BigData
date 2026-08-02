from __future__ import annotations

import posixpath
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Callable

from src.storage.base import CleanupTarget, PublishPolicy, StagingArea, StorageBackend, StorageLocation, StoragePathError, StoragePublishError, StorageReference


Runner = Callable[..., subprocess.CompletedProcess]


class HdfsStorage(StorageBackend):
    """Optional real DFS backend implemented with the `hdfs dfs` CLI."""

    def __init__(self, root: str, *, runner: Runner = subprocess.run) -> None:
        normalized = "/" + root.strip().strip("/")
        self._root_path = posixpath.normpath(normalized)
        self._runner = runner
        self._root = self._location(self._root_path)

    @property
    def backend_name(self) -> str:
        return "hdfs"

    @property
    def root(self) -> StorageLocation:
        return self._root

    def _logical(self, reference: StorageReference) -> str:
        if isinstance(reference, StorageLocation):
            if reference.backend_name != self.backend_name:
                raise StoragePathError("storage location belongs to another backend")
            supplied = reference.logical_path
        else:
            supplied = str(reference)
        if supplied.startswith("hdfs://"):
            supplied = "/" + supplied.split("/", 3)[-1]
        candidate = posixpath.normpath(
            supplied if supplied.startswith("/") else posixpath.join(self._root_path, supplied)
        )
        if candidate != self._root_path and not candidate.startswith(self._root_path + "/"):
            raise StoragePathError(f"HDFS path escapes configured root: {reference}")
        return candidate

    def _location(self, path: str) -> StorageLocation:
        logical = "" if path == self._root_path else posixpath.relpath(path, self._root_path)
        return StorageLocation(self.backend_name, logical, f"hdfs://{path}")

    def _run(self, *arguments: str, input_bytes: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess:
        return self._runner(
            ["hdfs", "dfs", *arguments],
            input=input_bytes,
            capture_output=True,
            check=check,
        )

    def location(self, path: StorageReference) -> StorageLocation:
        return self._location(self._logical(path))

    def join(self, base: StorageReference, *parts: str) -> StorageLocation:
        return self.location(posixpath.join(self._logical(base), *parts))

    def exists(self, path: StorageReference) -> bool:
        return self._run("-test", "-e", self._logical(path), check=False).returncode == 0

    def read_bytes(self, path: StorageReference) -> bytes:
        return bytes(self._run("-cat", self._logical(path)).stdout)

    def read_text(self, path: StorageReference, *, encoding: str = "utf-8") -> str:
        return self.read_bytes(path).decode(encoding)

    def write_bytes(self, path: StorageReference, data: bytes, *, fail_if_exists: bool = True) -> StorageLocation:
        destination = self._logical(path)
        if fail_if_exists and self.exists(destination):
            raise FileExistsError(f"HDFS output already exists: {destination}")
        self._run("-mkdir", "-p", posixpath.dirname(destination))
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(data)
            local_name = handle.name
        try:
            arguments = ["-put"]
            if not fail_if_exists:
                arguments.append("-f")
            self._run(*arguments, local_name, destination)
        finally:
            Path(local_name).unlink(missing_ok=True)
        return self._location(destination)

    def write_text(self, path: StorageReference, data: str, *, encoding: str = "utf-8", fail_if_exists: bool = True) -> StorageLocation:
        return self.write_bytes(path, data.encode(encoding), fail_if_exists=fail_if_exists)

    def create_staging(self, parent: StorageReference, *, prefix: str, suffix: str = ".staging") -> StagingArea:
        remote = posixpath.join(self._logical(parent), f"{prefix}{uuid.uuid4().hex}{suffix}")
        local = Path(tempfile.mkdtemp(prefix="hdfs-materialization-"))
        return StagingArea(self._location(remote), local)

    def mark_success(self, staging: StagingArea, *, relative_directory: str = "") -> StorageLocation:
        remote = self._logical(staging.location)
        if self.exists(remote):
            raise FileExistsError(f"HDFS staging already exists: {remote}")
        self._run("-mkdir", "-p", posixpath.dirname(remote))
        self._run("-put", str(staging.local_path), remote)
        marker = posixpath.join(remote, relative_directory, "_SUCCESS")
        self._run("-touchz", marker)
        return self._location(marker)

    def publish(self, staging: StagingArea, destination: StorageReference, *, success_marker: str = "_SUCCESS", policy: PublishPolicy = PublishPolicy.FAIL_IF_EXISTS) -> StorageLocation:
        source = self._logical(staging.location)
        target = self._logical(destination)
        marker = posixpath.join(source, success_marker)
        if not self.exists(marker):
            raise StoragePublishError(f"HDFS staging is missing _SUCCESS: {marker}")
        if policy is PublishPolicy.FAIL_IF_EXISTS:
            if self.exists(target):
                raise FileExistsError(f"HDFS output already exists: {target}")
            self._run("-mkdir", "-p", posixpath.dirname(target))
            self._run("-mv", source, target)
        elif policy is PublishPolicy.LEGACY_REPLACE:
            backup = f"{target}.backup-{uuid.uuid4().hex}"
            had_target = self.exists(target)
            if had_target:
                self._run("-mv", target, backup)
            try:
                self._run("-mv", source, target)
            except BaseException as error:
                if had_target:
                    self._run("-mv", backup, target, check=False)
                raise StoragePublishError("HDFS replacement failed") from error
            if had_target:
                self._run("-rm", "-r", "-f", backup, check=False)
        else:
            raise ValueError(f"unsupported publish policy: {policy}")
        shutil.rmtree(staging.local_path, ignore_errors=True)
        return self._location(target)

    def cleanup(self, target: CleanupTarget) -> None:
        if isinstance(target, StagingArea):
            remote = self._logical(target.location)
            if remote == self._root_path:
                raise StoragePathError("refusing to remove HDFS root")
            self._run("-rm", "-r", "-f", remote, check=False)
            shutil.rmtree(target.local_path, ignore_errors=True)
            return
        remote = self._logical(target)
        if remote == self._root_path:
            raise StoragePathError("refusing to remove HDFS root")
        self._run("-rm", "-r", "-f", remote, check=False)
