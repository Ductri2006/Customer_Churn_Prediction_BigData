from __future__ import annotations

import argparse
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from src.common.io_utils import (
    storage_backend_for_root,
    validate_identifier,
    write_json_atomic,
)
from src.module_d.jobs.jt_d1_evaluation.driver import run_d1
from src.module_d.jobs.jt_d2_service_statistics.driver import run_d2
from src.module_d.jobs.jt_d3_segment_statistics.driver import run_d3
from src.module_d.jobs.jt_d4_final_report.driver import run_d4
from src.storage.base import StorageBackend


def run_module_d(
    prediction_csv: Path,
    output_root: Path,
    *,
    run_id: str,
    model_version: str,
    storage: StorageBackend | None = None,
) -> dict[str, Any]:
    """Chay D1-D3 song song, sau do D4 join va publish atomically."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if not prediction_csv.is_file():
        raise FileNotFoundError(f"Khong tim thay prediction detail: {prediction_csv}")
    backend, output_location = storage_backend_for_root(output_root, storage)
    run_root = backend.join(output_location, run_id)
    destination = backend.join(run_root, "module-d")
    if backend.exists(destination):
        raise FileExistsError(f"Module D cua run da ton tai: {destination}")

    staging_area = backend.create_staging(
        run_root,
        prefix=".module-d.",
        suffix=".staging",
    )
    staging = staging_area.local_path
    try:
        stage_root = staging / "stage"
        d1_dir = stage_root / "d1"
        d2_dir = stage_root / "d2"
        d3_dir = stage_root / "d3"

        # Ba job doc lap nen co the chay dong thoi. D4 chi duoc goi sau
        # khi future.result() cua ca ba job deu khong nem exception.
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="module-d") as pool:
            futures = {
                "D1": pool.submit(
                    run_d1,
                    prediction_csv,
                    d1_dir,
                    run_id=run_id,
                    model_version=model_version,
                ),
                "D2": pool.submit(
                    run_d2,
                    prediction_csv,
                    d2_dir,
                    run_id=run_id,
                    model_version=model_version,
                ),
                "D3": pool.submit(
                    run_d3,
                    prediction_csv,
                    d3_dir,
                    run_id=run_id,
                    model_version=model_version,
                ),
            }
            reports = {name: future.result() for name, future in futures.items()}

        d4_dir = stage_root / "d4"
        final_report = run_d4(
            d1_dir / "evaluation.json",
            d2_dir / "service_statistics.json",
            d3_dir / "segment_statistics.json",
            d4_dir,
            run_id=run_id,
            model_version=model_version,
        )

        # Publish only consolidated artifacts. Per-job stage files are local
        # execution details and are removed before the DFS commit.
        for source, target in (
            (d1_dir / "evaluation.json", staging / "evaluation" / "evaluation.json"),
            (d2_dir / "service_statistics.json", staging / "service" / "service_statistics.json"),
            (d3_dir / "segment_statistics.json", staging / "segment" / "segment_statistics.json"),
            (d1_dir / "manifest.json", staging / "evaluation" / "manifest.json"),
            (d2_dir / "manifest.json", staging / "service" / "manifest.json"),
            (d3_dir / "manifest.json", staging / "segment" / "manifest.json"),
            (d4_dir / "final_report.json", staging / "reports" / "final_report.json"),
            (d4_dir / "report_manifest.json", staging / "reports" / "report_manifest.json"),
        ):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        shutil.copy2(
            d1_dir / "evaluation.json",
            staging / "reports" / "evaluation_report.json",
        )
        write_json_atomic(
            staging / "reports" / "statistics_report.json",
            {
                "runId": run_id,
                "modelVersion": model_version,
                "serviceStatistics": reports["D2"],
                "segmentStatistics": reports["D3"],
            },
        )
        write_json_atomic(
            staging / "manifests" / "module_d_manifest.json",
            {
                **final_report,
                "sources": {
                    "predictionDetail": str(prediction_csv.resolve()),
                    "D1": f"{run_id}/module-d/evaluation/evaluation.json",
                    "D2": f"{run_id}/module-d/service/service_statistics.json",
                    "D3": f"{run_id}/module-d/segment/segment_statistics.json",
                },
            },
        )
        shutil.rmtree(stage_root)
        backend.mark_success(staging_area)
        published = backend.publish(staging_area, destination)
    except BaseException:
        backend.cleanup(staging_area)
        raise

    final_report["publishedModulePath"] = published.uri
    return final_report


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Module D: evaluation va reporting")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    report = run_module_d(
        args.input,
        args.output_root,
        run_id=args.run_id,
        model_version=args.model_version,
    )
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
