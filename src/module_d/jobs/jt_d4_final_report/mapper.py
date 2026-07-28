from __future__ import annotations

from typing import Any


def map_report(source: str, report: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Gan report vao runId de reducer co the join ba nguon."""

    run_id = str(report.get("runId", ""))
    if not run_id:
        raise ValueError(f"Report {source} thieu runId")
    return run_id, {"source": source, "report": report}
