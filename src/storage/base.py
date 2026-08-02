from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


@dataclass(frozen=True)
class StorageLocation:
    """Backend-neutral reference to a persisted storage location."""

    backend_name: str
    logical_path: str
    uri: str

    def __str__(self) -> str:
        return self.uri


@dataclass(frozen=True)
class StagingArea:
    """Backend location with a local materialization used by workers."""

    location: StorageLocation
    local_path: Path


class PublishPolicy(str, Enum):
    FAIL_IF_EXISTS = "fail-if-exists"
    LEGACY_REPLACE = "legacy-replace"


StorageReference = str | StorageLocation
CleanupTarget = StorageReference | StagingArea


class StoragePathError(ValueError):
    """Raised when a logical path escapes the configured storage root."""


class StoragePublishError(RuntimeError):
    """Raised when a staged output cannot be safely published."""


class StorageBackend(ABC):
    """Backend-neutral contract used by module publish orchestration."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def root(self) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def location(self, path: StorageReference) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def join(
        self,
        base: StorageReference,
        *parts: str,
    ) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def exists(self, path: StorageReference) -> bool:
        raise NotImplementedError

    @abstractmethod
    def read_bytes(self, path: StorageReference) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def read_text(self, path: StorageReference, *, encoding: str = "utf-8") -> str:
        raise NotImplementedError

    @abstractmethod
    def write_bytes(
        self,
        path: StorageReference,
        data: bytes,
        *,
        fail_if_exists: bool = True,
    ) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def write_text(
        self,
        path: StorageReference,
        data: str,
        *,
        encoding: str = "utf-8",
        fail_if_exists: bool = True,
    ) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def create_staging(
        self,
        parent: StorageReference,
        *,
        prefix: str,
        suffix: str = ".staging",
    ) -> StagingArea:
        raise NotImplementedError

    @abstractmethod
    def mark_success(
        self,
        staging: StagingArea,
        *,
        relative_directory: str = "",
    ) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def publish(
        self,
        staging: StagingArea,
        destination: StorageReference,
        *,
        success_marker: str = "_SUCCESS",
        policy: PublishPolicy = PublishPolicy.FAIL_IF_EXISTS,
    ) -> StorageLocation:
        raise NotImplementedError

    @abstractmethod
    def cleanup(self, target: CleanupTarget) -> None:
        raise NotImplementedError
