from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import validate_identifier
from src.module_a.run import run_module_a
from src.module_b.training.train import train_model
from src.module_c.run import run_module_c
from src.module_d.run import run_module_d


def run_concept1_local(
    input_csv: Path,
    output_root: Path,
    *,
    run_id: str,
    training_run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Chay tron ven A -> B -> C -> D bang mot ham local de hoc va debug."""

    validate_identifier(run_id, "run_id")
    validate_identifier(training_run_id, "training_run_id")
    validate_identifier(model_version, "model_version")
    output_root.mkdir(parents=True, exist_ok=True)

    module_a = run_module_a(input_csv, output_root / "runs", run_id=run_id)
    module_a_root = output_root / "runs" / run_id / "module-a"
    model_dir = output_root / "models" / training_run_id
    if model_dir.exists():
        raise FileExistsError(f"Model output da ton tai: {model_dir}")
    model_manifest = train_model(
        module_a_root / "train" / "train.csv",
        model_dir,
        training_run_id=training_run_id,
        model_version=model_version,
    )
    module_c = run_module_c(
        module_a_root / "test" / "test.csv",
        model_dir / "churn_pipeline.joblib",
        output_root / "runs",
        run_id=run_id,
        expected_model_version=model_version,
    )
    detail_path = (
        output_root
        / "runs"
        / run_id
        / "module-c"
        / "details"
        / "prediction_detail.csv"
    )
    module_d = run_module_d(
        detail_path,
        output_root / "runs",
        run_id=run_id,
        model_version=model_version,
    )
    final_report = (
        output_root
        / "runs"
        / run_id
        / "module-d"
        / "reports"
        / "final_report.json"
    )
    return {
        "status": "SUCCESS",
        "runId": run_id,
        "trainingRunId": training_run_id,
        "modelVersion": str(model_manifest["modelVersion"]),
        "modules": {"A": "SUCCESS", "B": "SUCCESS", "C": "SUCCESS", "D": "SUCCESS"},
        "moduleA": module_a,
        "moduleC": module_c,
        "moduleD": module_d,
        "modelManifest": str((model_dir / "model_manifest.json").resolve()),
        "finalReport": str(final_report.resolve()),
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Chay Concept 1 local A-B-C-D")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--training-run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    result = run_concept1_local(
        args.input,
        args.output_root,
        run_id=args.run_id,
        training_run_id=args.training_run_id,
        model_version=args.model_version,
    )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
