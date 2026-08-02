from __future__ import annotations

import json
from pathlib import Path

from src.storage.base import StorageBackend
from src.storage.local_filesystem import LocalFilesystemStorage
from src.storage.hdfs import HdfsStorage


def create_storage_backend(config_path: Path) -> StorageBackend:
    with config_path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError("Storage config must be a JSON object")

    backend = str(config.get("backend", "")).strip()
    if backend == "hdfs":
        hdfs_config = config.get("hdfs")
        if not isinstance(hdfs_config, dict):
            raise ValueError("hdfs config must be a JSON object")
        root = hdfs_config.get("root")
        if not isinstance(root, str) or not root.strip():
            raise ValueError("hdfs.root must be a non-empty string")
        return HdfsStorage(root)
    if backend != "local-filesystem":
        raise ValueError(f"Unsupported storage backend: {backend or '<missing>'}")

    local_config = config.get("localFilesystem")
    if not isinstance(local_config, dict):
        raise ValueError("localFilesystem config must be a JSON object")
    raw_root = local_config.get("root")
    if not isinstance(raw_root, str) or not raw_root.strip():
        raise ValueError("localFilesystem.root must be a non-empty string")
    root = Path(raw_root)
    if not root.is_absolute():
        root = config_path.parent / root
    return LocalFilesystemStorage(root)
