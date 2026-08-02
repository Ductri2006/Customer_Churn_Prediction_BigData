from __future__ import annotations

from typing import Any

from src.common.time_utils import utc_now_iso
from src.ingestion.schema_inspector import CsvInspection


def build_ingest_manifest(
    *,
    ingest_id: str,
    dataset_version: str,
    source_file: str,
    inspection: CsvInspection,
    collision_warnings: list[str],
) -> dict[str, Any]:
    return {
        "ingestId": ingest_id,
        "datasetVersion": dataset_version,
        "sourceFile": source_file,
        "labelMode": inspection.label_mode,
        "status": "VALIDATED",
        "rowCounts": {"input": inspection.row_count, "accepted": inspection.row_count},
        "schema": list(inspection.columns),
        "duplicatePolicy": {
            "withinFile": "REJECT",
            "historicalCustomerId": "WARNING_ONLY",
            "historicalMerge": False,
        },
        "collisionWarnings": collision_warnings,
        "checksums": {"sourceSha256": inspection.sha256},
        "paths": {
            "raw": f"datasets/{dataset_version}/raw/{source_file}",
            "manifest": f"datasets/{dataset_version}/manifests/ingest_manifest.json",
        },
        "createdAt": utc_now_iso(),
    }
