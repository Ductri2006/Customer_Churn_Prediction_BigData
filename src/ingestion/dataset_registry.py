from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from src.common.io_utils import storage_backend_for_root, write_json_atomic
from src.ingestion.duplicate_policy import customer_id_hash
from src.storage.base import StorageBackend


def publish_dataset(
    input_csv: Path,
    output_root: Path,
    manifest: dict[str, Any],
    customer_ids: tuple[str, ...],
    *,
    storage: StorageBackend | None = None,
) -> str:
    backend, root = storage_backend_for_root(output_root, storage)
    datasets = backend.join(root, "datasets")
    destination = backend.join(datasets, str(manifest["datasetVersion"]))
    if backend.exists(destination):
        raise FileExistsError(f"datasetVersion already exists: {destination}")
    staging = backend.create_staging(datasets, prefix=".ingest-", suffix=".staging")
    try:
        raw = staging.local_path / "raw" / input_csv.name
        raw.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(input_csv, raw)
        write_json_atomic(
            staging.local_path / "manifests" / "ingest_manifest.json", manifest
        )
        schema = {
            "labelMode": manifest["labelMode"],
            "columns": manifest["schema"],
            "rowCount": manifest["rowCounts"]["input"],
        }
        write_json_atomic(staging.local_path / "quality" / "schema.json", schema)
        index = staging.local_path / "quality" / "customer_ids.sha256"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text(
            "".join(f"{customer_id_hash(value)}\n" for value in sorted(customer_ids)),
            encoding="ascii",
        )
        backend.mark_success(staging)
        return backend.publish(staging, destination).uri
    except BaseException:
        backend.cleanup(staging)
        raise
