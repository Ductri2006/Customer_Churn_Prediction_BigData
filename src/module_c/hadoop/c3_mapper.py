from __future__ import annotations

import json
import sys

from src.module_c.hadoop.streaming_common import emit


def main() -> int:
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        manifest = json.loads(text)
        job_name = str(manifest.get("jobName", ""))
        if "C1" in job_name:
            source = "C1"
        elif "C2" in job_name:
            source = "C2"
        else:
            raise ValueError(f"Unsupported manifest in JT-C3 input: {job_name!r}")
        emit(str(manifest["runId"]), {"source": source, "manifest": manifest})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
