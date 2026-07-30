from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from src.common.io_utils import (
    publish_directory_atomically,
    remove_staging_directory,
    validate_identifier,
)
from src.common.model_artifact import load_model_artifact
from src.module_c.jobs.jt_c1_batch_scoring.driver import run_c1
from src.module_c.jobs.jt_c2_classify_risk.driver import run_c2
from src.module_c.jobs.jt_c3_run_summary.driver import run_c3


def run_module_c(
    input_csv: Path,
    model_artifact: Path,
    output_root: Path,
    *,
    run_id: str,
    expected_model_version: str | None = None,
) -> dict[str, Any]:
    """Run C1-C3 and atomically publish one complete Module C run."""
    validate_identifier(run_id, "run_id")
    _, metadata = load_model_artifact(
        model_artifact,
        expected_model_version=expected_model_version,
    )
    destination = output_root / run_id
    module_destination = destination / "module-c"
    # Khi Concept 1 da co Module A trong cung run, chi publish them subtree
    # module-c. Cach nay giu duoc hop dong cu (run_module_c doc lap) va cho
    # phep A -> B -> C -> D dung chung mot runId.
    merge_into_existing_run = destination.exists()
    if merge_into_existing_run and module_destination.exists():
        raise FileExistsError(f"Module C output already exists: {module_destination}")
    output_root.mkdir(parents=True, exist_ok=True)
    staging_parent = destination.parent if merge_into_existing_run else output_root
    staging = Path(
        tempfile.mkdtemp(
            prefix=f".{run_id}.module-c.",
            suffix=".staging",
            dir=staging_parent,
        )
    )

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
        (module_c_root / "_SUCCESS").touch()
        if merge_into_existing_run:
            publish_directory_atomically(module_c_root, module_destination)
            # Staging luc nay da rong sau khi move module-c; xoa de workspace
            # khong con thu muc tam neu che do gop run dang duoc dung.
            staging.rmdir()
        else:
            publish_directory_atomically(staging, destination)
    except BaseException:
        remove_staging_directory(staging)
        raise

    summary["publishedRunPath"] = str(destination.resolve())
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
