from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def normalize_manifests(
    a1_manifest: Mapping[str, Any],
    a2_manifest: Mapping[str, Any],
) -> list[tuple[str, str, Any]]:
    """Chuyển hai manifest thành các metric record có chung key runId."""

    run_id = str(a1_manifest["runId"])
    return [
        (run_id, "inputRows", int(a1_manifest["inputRows"])),
        (run_id, "validRowsA1", int(a1_manifest["validRows"])),
        (run_id, "invalidRows", int(a1_manifest["invalidRows"])),
        (run_id, "validRowsA2", int(a2_manifest["validRows"])),
        (run_id, "trainRows", int(a2_manifest["trainRows"])),
        (run_id, "testRows", int(a2_manifest["testRows"])),
        (run_id, "duplicateCount", int(a2_manifest["duplicateCount"])),
        (run_id, "errorCounts", dict(a1_manifest.get("errorCounts", {}))),
    ]
