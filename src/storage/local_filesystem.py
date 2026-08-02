from __future__ import annotations

import logging
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from src.storage.base import (
    CleanupTarget,
    PublishPolicy,
    StagingArea,
    StorageBackend,
    StorageLocation,
    StoragePathError,
    StoragePublishError,
    StorageReference,
)


LOGGER = logging.getLogger(__name__)


class LocalFilesystemStorage(StorageBackend):
    """Single-machine backend that simulates the DFS storage contract."""

    _BACKUP_PATH_ATTEMPTS = 100

    def __init__(self, root: str | Path) -> None:
        self._root_path = Path(root).resolve()
        self._root_path.mkdir(parents=True, exist_ok=True)
        self._root = self._to_location(self._root_path)

    @property
    def backend_name(self) -> str:
        return "local-filesystem"

    @property
    def root(self) -> StorageLocation:
        return self._root

    def _to_location(self, path: Path) -> StorageLocation:
        resolved = path.resolve()
        logical_path = (
            ""
            if resolved == self._root_path
            else resolved.relative_to(self._root_path).as_posix()
        )
        return StorageLocation(
            backend_name=self.backend_name,
            logical_path=logical_path,
            uri=str(resolved),
        )

    def _path(self, reference: StorageReference) -> Path:
        if isinstance(reference, StorageLocation):
            if reference.backend_name != self.backend_name:
                raise StoragePathError(
                    f"Storage location belongs to {reference.backend_name}, "
                    f"not {self.backend_name}"
                )
            supplied = Path(reference.uri)
        else:
            supplied = Path(reference)
        candidate = (
            supplied.resolve()
            if supplied.is_absolute()
            else (self._root_path / supplied).resolve()
        )
        if candidate != self._root_path and self._root_path not in candidate.parents:
            raise StoragePathError(
                f"Storage path escapes configured root {self._root_path}: {reference}"
            )
        return candidate

    def location(self, path: StorageReference) -> StorageLocation:
        return self._to_location(self._path(path))

    def join(
        self,
        base: StorageReference,
        *parts: str,
    ) -> StorageLocation:
        return self.location(str(self._path(base).joinpath(*parts)))

    def exists(self, path: StorageReference) -> bool:
        return self._path(path).exists()

    def read_bytes(self, path: StorageReference) -> bytes:
        return self._path(path).read_bytes()

    def read_text(self, path: StorageReference, *, encoding: str = "utf-8") -> str:
        return self._path(path).read_text(encoding=encoding)

    def write_bytes(
        self,
        path: StorageReference,
        data: bytes,
        *,
        fail_if_exists: bool = True,
    ) -> StorageLocation:
        destination = self._path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        mode = "xb" if fail_if_exists else "wb"
        with destination.open(mode) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        return self._to_location(destination)

    def write_text(
        self,
        path: StorageReference,
        data: str,
        *,
        encoding: str = "utf-8",
        fail_if_exists: bool = True,
    ) -> StorageLocation:
        return self.write_bytes(
            path,
            data.encode(encoding),
            fail_if_exists=fail_if_exists,
        )

    def create_staging(
        self,
        parent: StorageReference,
        *,
        prefix: str,
        suffix: str = ".staging",
    ) -> StagingArea:
        parent_path = self._path(parent)
        parent_path.mkdir(parents=True, exist_ok=True)
        local_path = Path(
            tempfile.mkdtemp(
                prefix=prefix,
                suffix=suffix,
                dir=parent_path,
            )
        )
        return StagingArea(
            location=self._to_location(local_path),
            local_path=local_path,
        )

    def _validated_staging_path(self, staging: StagingArea) -> Path:
        location_path = self._path(staging.location)
        local_path = staging.local_path.resolve()
        if location_path != local_path:
            raise StoragePathError("Staging local path does not match its location")
        return local_path

    def mark_success(
        self,
        staging: StagingArea,
        *,
        relative_directory: str = "",
    ) -> StorageLocation:
        staging_path = self._validated_staging_path(staging)
        directory_path = (staging_path / relative_directory).resolve()
        if directory_path != staging_path and staging_path not in directory_path.parents:
            raise StoragePathError("Success directory escapes the staging area")
        if not directory_path.exists():
            raise FileNotFoundError(f"Staging directory does not exist: {directory_path}")
        if not directory_path.is_dir():
            raise NotADirectoryError(f"Staging path is not a directory: {directory_path}")
        return self.write_bytes(str(directory_path / "_SUCCESS"), b"")

    def publish(
        self,
        staging: StagingArea,
        destination: StorageReference,
        *,
        success_marker: str = "_SUCCESS",
        policy: PublishPolicy = PublishPolicy.FAIL_IF_EXISTS,
    ) -> StorageLocation:
        staging_path = self._validated_staging_path(staging)
        destination_path = self._path(destination)
        if not staging_path.exists():
            raise FileNotFoundError(f"Staging directory does not exist: {staging_path}")
        if not staging_path.is_dir():
            raise NotADirectoryError(f"Staging path is not a directory: {staging_path}")

        supplied_marker = Path(success_marker)
        marker_path = (
            supplied_marker.resolve()
            if supplied_marker.is_absolute()
            else (staging_path / supplied_marker).resolve()
        )
        if marker_path != staging_path and staging_path not in marker_path.parents:
            raise StoragePublishError("Success marker must be inside the staging directory")
        if not marker_path.exists():
            raise StoragePublishError(
                f"Staging output is not committed; missing _SUCCESS: {marker_path}"
            )
        if not marker_path.is_file():
            raise StoragePublishError(f"Success marker is not a file: {marker_path}")

        destination_path.parent.mkdir(parents=True, exist_ok=True)
        if staging_path.stat().st_dev != destination_path.parent.stat().st_dev:
            raise StoragePublishError(
                "Atomic local publish requires staging and destination on the same filesystem"
            )
        if policy is PublishPolicy.FAIL_IF_EXISTS:
            if destination_path.exists():
                raise FileExistsError(f"Run output already exists: {destination_path}")
            os.replace(staging_path, destination_path)
            return self._to_location(destination_path)
        if policy is not PublishPolicy.LEGACY_REPLACE:
            raise ValueError(f"Unsupported publish policy: {policy}")
        return self._replace_existing(staging_path, destination_path)

    def _replace_existing(
        self,
        staging_path: Path,
        destination_path: Path,
    ) -> StorageLocation:
        if not destination_path.exists():
            os.replace(staging_path, destination_path)
            return self._to_location(destination_path)

        backup_path = self._unused_backup_path(destination_path)
        os.replace(destination_path, backup_path)
        try:
            os.replace(staging_path, destination_path)
        except BaseException:
            try:
                os.replace(backup_path, destination_path)
            except BaseException as restore_error:
                raise StoragePublishError(
                    "Model replacement failed and the previous output could not be "
                    f"restored; recovery location: {backup_path}"
                ) from restore_error
            raise

        try:
            self._remove_path(backup_path)
        except OSError:
            LOGGER.warning(
                "Published replacement but could not remove backup %s",
                backup_path,
                exc_info=True,
            )
        return self._to_location(destination_path)

    def _unused_backup_path(self, destination_path: Path) -> Path:
        for _ in range(self._BACKUP_PATH_ATTEMPTS):
            backup_path = destination_path.with_name(
                f".{destination_path.name}.{uuid.uuid4().hex}.backup"
            )
            if not backup_path.exists():
                return backup_path
        raise StoragePublishError(
            "Could not allocate an unused recovery backup path for "
            f"{destination_path}"
        )

    def _remove_path(self, path: Path) -> None:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)

    def cleanup(self, target: CleanupTarget) -> None:
        path = (
            self._validated_staging_path(target)
            if isinstance(target, StagingArea)
            else self._path(target)
        )
        if path == self._root_path:
            raise StoragePathError("Refusing to remove the configured storage root")
        self._remove_path(path)
