from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import read_json, validate_identifier, write_json_atomic
from src.module_d.jobs.jt_d4_final_report.reducer import join_reports


def run_d4(
    d1_report_path: Path,
    d2_report_path: Path,
    d3_report_path: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Ghep D1-D3 va publish final report sau khi kiem tra day du."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"JT-D4 output da ton tai: {output_dir}")

    reports = {
        "D1": read_json(d1_report_path),
        "D2": read_json(d2_report_path),
        "D3": read_json(d3_report_path),
    }
    final_report = join_reports(
        [
            {"source": source, "report": report}
            for source, report in reports.items()
        ],
        run_id=run_id,
        model_version=model_version,
    )
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "final_report.json", final_report)
    manifest: dict[str, Any] = {
        "jobId": f"JT-D4-{run_id}",
        "jobName": "JT-D4 Final Report",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "sources": {
            "D1": str(d1_report_path.resolve()),
            "D2": str(d2_report_path.resolve()),
            "D3": str(d3_report_path.resolve()),
        },
        "output": str((output_dir / "final_report.json").resolve()),
    }
    write_json_atomic(output_dir / "report_manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return final_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chay JT-D4 Final Report")
    parser.add_argument("--d1", required=True, type=Path)
    parser.add_argument("--d2", required=True, type=Path)
    parser.add_argument("--d3", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    report = run_d4(
        args.d1,
        args.d2,
        args.d3,
        args.output_dir,
        run_id=args.run_id,
        model_version=args.model_version,
    )
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
