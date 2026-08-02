from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from enum import Enum
from pathlib import Path
from typing import Any

from src.common.io_utils import (
    storage_backend_for_root,
    validate_identifier,
)
from src.common.model_artifact import load_model_artifact
from src.module_c.jobs.jt_c1_batch_scoring.driver import run_c1
from src.module_c.jobs.jt_c2_classify_risk.driver import run_c2
from src.module_c.jobs.jt_c3_run_summary.driver import run_c3
from src.storage.base import StagingArea, StorageBackend


LOGGER = logging.getLogger(__name__)


class _PublishState(Enum):
    PRE_COMMIT = "PRE_COMMIT"
    COMMITTED = "COMMITTED"
    POST_COMMIT_HOUSEKEEPING = "POST_COMMIT_HOUSEKEEPING"


def run_module_c(
    input_csv: Path,
    model_artifact: Path,
    output_root: Path,
    *,
    run_id: str,
    expected_model_version: str | None = None,
    storage: StorageBackend | None = None,
) -> dict[str, Any]:
    """Run C1-C3 and atomically publish one complete Module C run."""
    validate_identifier(run_id, "run_id")
    _, metadata = load_model_artifact(
        model_artifact,
        expected_model_version=expected_model_version,
    )
    backend, output_location = storage_backend_for_root(output_root, storage)
    destination = backend.join(output_location, run_id)
    module_destination = backend.join(destination, "module-c")
    # Khi Concept 1 da co Module A trong cung run, chi publish them subtree
    # module-c. Cach nay giu duoc hop dong cu (run_module_c doc lap) va cho
    # phep A -> B -> C -> D dung chung mot runId.
    merge_into_existing_run = backend.exists(destination)
    if merge_into_existing_run and backend.exists(module_destination):
        raise FileExistsError(f"Module C output already exists: {module_destination}")
    staging_parent = output_location
    staging_area = backend.create_staging(
        staging_parent,
        prefix=f".{run_id}.module-c.",
        suffix=".staging",
    )
    staging = staging_area.local_path
    state = _PublishState.PRE_COMMIT

    try:
        module_c_root = staging / "module-c"
        c1_dir = module_c_root / "stage" / "scored"
        details_dir = module_c_root / "details"
        summary_dir = module_c_root / "summary"
        rejected_dir = module_c_root / "rejected"

        c1_manifest = run_c1(
            input_csv,
            model_artifact,
            c1_dir,
            run_id=run_id,
            expected_model_version=str(metadata["modelVersion"]),
        )
        c2_manifest = run_c2(
            c1_dir / "scored_detail.csv",
            model_artifact,
            details_dir,
            run_id=run_id,
            expected_model_version=str(metadata["modelVersion"]),
        )
        rejected_dir.mkdir(parents=True, exist_ok=True)
        summary_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            c1_dir / "prediction_rejected.csv",
            rejected_dir / "prediction_rejected.csv",
        )
        shutil.copy2(
            details_dir / "classification_counts.json",
            summary_dir / "classification_counts.json",
        )
        shutil.copy2(
            details_dir / "risk_summary.json",
            summary_dir / "risk_summary.json",
        )

        output_locations = {
            "details": f"{run_id}/module-c/details/prediction_detail.csv",
            "summary": f"{run_id}/module-c/summary/prediction_summary.json",
            "rejected": f"{run_id}/module-c/rejected/prediction_rejected.csv",
        }
        summary = run_c3(
            c1_dir / "manifest.json",
            details_dir / "manifest.json",
            summary_dir,
            run_id=run_id,
            output_locations=output_locations,
        )
        # C1's scored detail is only an input for C2/C3. The consolidated
        # details/summary/rejected artifacts above are the durable contract.
        # Do not publish local execution stages into DFS.
        shutil.rmtree(module_c_root / "stage")
        module_area = StagingArea(
            location=backend.join(staging_area.location, "module-c"),
            local_path=module_c_root,
        )
        backend.mark_success(module_area)
        if merge_into_existing_run:
            backend.publish(module_area, module_destination)
            state = _PublishState.COMMITTED
            state = _PublishState.POST_COMMIT_HOUSEKEEPING
            try:
                backend.cleanup(staging_area)
            except BaseException:
                LOGGER.warning(
                    "Module C published successfully but staging cleanup failed: %s",
                    staging_area.location.uri,
                    exc_info=True,
                )
        else:
            backend.publish(
                staging_area,
                destination,
                success_marker="module-c/_SUCCESS",
            )
            state = _PublishState.COMMITTED
    except BaseException:
        if state is _PublishState.PRE_COMMIT:
            try:
                backend.cleanup(staging_area)
            except BaseException:
                LOGGER.warning(
                    "Module C failed before publish and staging cleanup also failed: %s",
                    staging_area.location.uri,
                    exc_info=True,
                )
        raise

    summary["publishedRunPath"] = destination.uri
    summary["jobs"] = {
        "C1": c1_manifest["status"],
        "C2": c2_manifest["status"],
        "C3": "SUCCESS",
    }
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Module C: run JT-C1, JT-C2 and JT-C3 atomically."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-model-version")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    summary = run_module_c(
        args.input,
        args.model,
        args.output_root,
        run_id=args.run_id,
        expected_model_version=args.expected_model_version,
    )
    json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
