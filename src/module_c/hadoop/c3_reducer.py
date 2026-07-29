from __future__ import annotations

import json
import sys

from src.module_c.hadoop.streaming_common import emit, parse_key_value
from src.module_c.jobs.jt_c3_run_summary.reducer import reduce_run


def main() -> int:
    current_run: str | None = None
    values: list[dict] = []

    def flush(run_id: str | None, grouped: list[dict]) -> None:
        if run_id is None:
            return
        c1 = [item["manifest"] for item in grouped if item["source"] == "C1"]
        c2 = [item["manifest"] for item in grouped if item["source"] == "C2"]
        if len(c1) != 1 or len(c2) != 1:
            raise ValueError("JT-C3 requires exactly one C1 and one C2 manifest")
        c1_manifest = c1[0]
        c2_manifest = c2[0]
        if c1_manifest["modelVersion"] != c2_manifest["modelVersion"]:
            raise ValueError("JT-C3 modelVersion mismatch")
        if float(c1_manifest["threshold"]) != float(c2_manifest["threshold"]):
            raise ValueError("JT-C3 threshold mismatch")
        summary = reduce_run(
            [
                (run_id, "inputRows", c1_manifest["inputRows"]),
                (run_id, "scoredRows", c1_manifest["scoredRows"]),
                (run_id, "rejectedRows", c1_manifest["rejectedRows"]),
                (
                    run_id,
                    "classificationCounts",
                    c2_manifest["classificationCounts"],
                ),
                (run_id, "riskCounts", c2_manifest["riskCounts"]),
            ],
            model_version=str(c1_manifest["modelVersion"]),
            threshold=float(c1_manifest["threshold"]),
            processed_at=str(c2_manifest.get("processedAt", "")),
            outputs={},
        )
        emit("SUMMARY", summary)

    for line in sys.stdin:
        key, raw_value = parse_key_value(line)
        value = json.loads(raw_value)
        if current_run is None:
            current_run = key
        if key != current_run:
            flush(current_run, values)
            current_run = key
            values = []
        values.append(value)
    flush(current_run, values)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
