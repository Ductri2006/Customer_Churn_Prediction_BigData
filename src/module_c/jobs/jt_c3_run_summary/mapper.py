from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def normalize_manifests(
    c1_manifest: Mapping[str, Any],
    c2_manifest: Mapping[str, Any],
) -> list[tuple[str, str, Any]]:
    run_id = str(c1_manifest["runId"])
    return [
        (run_id, "inputRows", int(c1_manifest["inputRows"])),
        (run_id, "scoredRows", int(c1_manifest["scoredRows"])),
        (run_id, "rejectedRows", int(c1_manifest["rejectedRows"])),
        (
            run_id,
            "classificationCounts",
            dict(c2_manifest["classificationCounts"]),
        ),
        (run_id, "riskCounts", dict(c2_manifest["riskCounts"])),
    ]
