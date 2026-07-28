from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import read_json, validate_identifier, write_json_atomic
from src.common.exceptions import ContractError
from src.common.time_utils import utc_now_iso
from src.module_c.jobs.jt_c3_run_summary.mapper import normalize_manifests
from src.module_c.jobs.jt_c3_run_summary.reducer import reduce_run


def run_c3(
    c1_manifest_path: Path,
    c2_manifest_path: Path,
    output_dir: Path,
    *,
    run_id: str,
    output_locations: dict[str, str],
) -> dict[str, Any]:
    validate_identifier(run_id, "run_id")
    for manifest_path in (c1_manifest_path, c2_manifest_path):
        if not (manifest_path.parent / "_SUCCESS").is_file():
            raise ContractError(
                f"JT-C3 input is not a committed upstream output: {manifest_path.parent}"
            )
    c1_manifest = read_json(c1_manifest_path)
    c2_manifest = read_json(c2_manifest_path)
    if c1_manifest["runId"] != run_id or c2_manifest["runId"] != run_id:
        raise ValueError("JT-C3 received manifests for a different runId")
    if c1_manifest["modelVersion"] != c2_manifest["modelVersion"]:
        raise ValueError("JT-C3 received inconsistent modelVersion values")
    if float(c1_manifest["threshold"]) != float(c2_manifest["threshold"]):
        raise ValueError("JT-C3 received inconsistent model thresholds")

    records = normalize_manifests(c1_manifest, c2_manifest)
    processed_at = utc_now_iso()
    summary = reduce_run(
        records,
        model_version=str(c1_manifest["modelVersion"]),
        threshold=float(c1_manifest["threshold"]),
        processed_at=processed_at,
        outputs=output_locations,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output_dir / "prediction_summary.json", summary)
    manifest: dict[str, Any] = {
        "jobId": f"JT-C3-{run_id}",
        "jobName": "JT-C3 Run Summary and Publish",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": c1_manifest["modelVersion"],
        "processedAt": processed_at,
        "sources": {
            "c1Manifest": str(c1_manifest_path.resolve()),
            "c2Manifest": str(c2_manifest_path.resolve()),
        },
        "output": str((output_dir / "prediction_summary.json").resolve()),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run logical job JT-C3.")
    parser.add_argument("--c1-manifest", required=True, type=Path)
    parser.add_argument("--c2-manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--details-path", required=True)
    parser.add_argument("--rejected-path", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    summary = run_c3(
        args.c1_manifest,
        args.c2_manifest,
        args.output_dir,
        run_id=args.run_id,
        output_locations={
            "details": args.details_path,
            "summary": "module-c/summary/prediction_summary.json",
            "rejected": args.rejected_path,
        },
    )
    json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
