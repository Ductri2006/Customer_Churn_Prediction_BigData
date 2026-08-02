from __future__ import annotations

import csv
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from src.common.exceptions import ContractError
from src.storage.base import StorageBackend, StorageLocation
from src.storage.local_filesystem import LocalFilesystemStorage


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def storage_backend_for_root(
    root: Path,
    storage: StorageBackend | None = None,
) -> tuple[StorageBackend, StorageLocation]:
    """Return an injected backend or the compatible local default."""

    if storage is None:
        backend = LocalFilesystemStorage(root)
        return backend, backend.root
    return storage, storage.location(str(root))


def validate_identifier(value: str, field_name: str) -> str:
    if not _SAFE_ID.fullmatch(value):
        raise ContractError(
            f"{field_name} must match {_SAFE_ID.pattern!r}; received {value!r}"
        )
    return value


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ContractError(f"Expected a JSON object in {path}")
    return value


def write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def write_csv_atomic(
    path: Path,
    rows: Iterable[Mapping[str, Any]],
    fieldnames: Sequence[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames,
                extrasaction="ignore",
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def publish_directory_atomically(staging_dir: Path, destination_dir: Path) -> None:
    """Publish a new run directory without exposing partially written output."""
    if destination_dir.exists():
        raise FileExistsError(f"Run output already exists: {destination_dir}")
    destination_dir.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staging_dir, destination_dir)


def remove_staging_directory(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
