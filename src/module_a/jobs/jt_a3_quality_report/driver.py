from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import read_json, validate_identifier, write_json_atomic
from src.common.time_utils import utc_now_iso
from src.module_a.jobs.jt_a3_quality_report.reducer import build_quality_report


def run_a3(
    a1_manifest_path: Path,
    a2_manifest_path: Path,
    output_dir: Path,
    *,
    run_id: str,
) -> dict[str, Any]:
    """Chạy JT-A3 và chỉ publish report sau khi counters đã đối soát."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"JT-A3 output đã tồn tại: {output_dir}")
    a1_manifest = read_json(a1_manifest_path)
    a2_manifest = read_json(a2_manifest_path)
    if a1_manifest.get("runId") != run_id or a2_manifest.get("runId") != run_id:
        raise ValueError("JT-A3 nhận manifest khác runId được yêu cầu")
    report = build_quality_report(a1_manifest, a2_manifest)
    processed_at = utc_now_iso()
    report["processedAt"] = processed_at
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "cleaning_report.json", report)
    manifest: dict[str, Any] = {
        "jobId": f"JT-A3-{run_id}",
        "jobName": "JT-A3 Quality Report",
        "status": "SUCCESS",
        "runId": run_id,
        "processedAt": processed_at,
        "sources": {
            "a1Manifest": str(a1_manifest_path.resolve()),
            "a2Manifest": str(a2_manifest_path.resolve()),
        },
        "output": str((output_dir / "cleaning_report.json").resolve()),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chạy logical job JT-A3.")
    parser.add_argument("--a1-manifest", required=True, type=Path)
    parser.add_argument("--a2-manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = run_a3(
        args.a1_manifest,
        args.a2_manifest,
        args.output_dir,
        run_id=args.run_id,
    )
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
