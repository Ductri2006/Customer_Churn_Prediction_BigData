from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from src.common.exceptions import ContractError


def join_reports(
    records: Iterable[Mapping[str, Any]],
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Kiem tra va ghep dung ba report D1/D2/D3."""

    sources: dict[str, dict[str, Any]] = {}
    for record in records:
        source = str(record["source"])
        report = dict(record["report"])
        if report.get("runId") != run_id:
            raise ContractError(f"{source} co runId khac yeu cau")
        if report.get("modelVersion") != model_version:
            raise ContractError(f"{source} co modelVersion khac yeu cau")
        sources[source] = report
    missing = [name for name in ("D1", "D2", "D3") if name not in sources]
    if missing:
        raise ContractError(f"D4 thieu required reports: {missing}")
    return {
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "jobs": {"D1": "SUCCESS", "D2": "SUCCESS", "D3": "SUCCESS", "D4": "SUCCESS"},
        "evaluation": sources["D1"],
        "serviceStatistics": sources["D2"],
        "segmentStatistics": sources["D3"],
    }
