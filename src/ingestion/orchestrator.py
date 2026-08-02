from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import validate_identifier
from src.common.model_artifact import load_model_artifact
from src.ingestion.dataset_registry import publish_dataset
from src.ingestion.duplicate_policy import find_historical_collisions
from src.ingestion.manifests import build_ingest_manifest
from src.ingestion.schema_inspector import inspect_csv
from src.module_a.run import run_module_a
from src.module_c.run import run_module_c
from src.module_d.run import run_module_d
from src.module_b.model_registry import ModelRegistry
from src.module_b.promotion import train_candidate
from src.storage.base import StorageBackend


def ingest_csv(
    input_csv: Path,
    output_root: Path,
    *,
    ingest_id: str,
    dataset_version: str | None = None,
    model_artifact: Path | None = None,
    storage: StorageBackend | None = None,
    auto_retrain: bool = True,
) -> dict[str, Any]:
    validate_identifier(ingest_id, "ingest_id")
    inspection = inspect_csv(input_csv)
    version = dataset_version or f"dataset-{ingest_id}-{inspection.sha256[:12]}"
    validate_identifier(version, "dataset_version")
    collisions = find_historical_collisions(output_root, inspection.customer_ids)
    manifest = build_ingest_manifest(
        ingest_id=ingest_id,
        dataset_version=version,
        source_file=input_csv.name,
        inspection=inspection,
        collision_warnings=collisions,
    )
    dataset_uri = publish_dataset(
        input_csv, output_root, manifest, inspection.customer_ids, storage=storage
    )
    result: dict[str, Any] = {
        "ingestId": ingest_id,
        "datasetVersion": version,
        "labelMode": inspection.label_mode,
        "status": "READY_FOR_CANDIDATE" if inspection.label_mode == "LABELED" else "VALIDATED",
        "datasetPath": dataset_uri,
        "collisionWarnings": collisions,
        "modelVersion": None,
        "predictionPath": None,
        "reportPath": None,
        "candidateStatus": "PENDING" if inspection.label_mode == "LABELED" else "NOT_APPLICABLE",
    }
    if inspection.label_mode == "LABELED" and auto_retrain:
        module_a = run_module_a(
            input_csv,
            output_root / "runs",
            run_id=ingest_id,
            test_percentage=20,
            storage=storage,
        )
        module_a_root = output_root / "runs" / ingest_id / "module-a"
        training_path = module_a_root / "train" / "train.csv"
        final_test_path = module_a_root / "test" / "test.csv"
        prediction_input = module_a_root / "valid" / "valid.csv"
        candidate = train_candidate(
            training_path,
            output_root / "models",
            final_test_csv=final_test_path,
            dataset_version=version,
            training_run_id=ingest_id,
        )
        result.update(
            status="RETRAINED",
            modelVersion=candidate["activeModelVersion"],
            candidateStatus=candidate["candidateStatus"],
            candidateModelVersion=candidate["modelVersion"],
            promotionStatus=candidate["candidateStatus"],
            qualityGate=candidate["qualityGate"],
            moduleAPath=module_a["publishedModulePath"],
            trainingPath=str(training_path),
            finalTestPath=str(final_test_path),
        )
        active_version = candidate["activeModelVersion"]
        if active_version:
            active_model = (
                output_root / "models" / "versions" / active_version / "churn_pipeline.joblib"
            )
            run_module_c(
                prediction_input,
                active_model,
                output_root / "runs",
                run_id=ingest_id,
                expected_model_version=active_version,
            )
            prediction_path = output_root / "runs" / ingest_id / "module-c" / "details" / "prediction_detail.csv"
            run_module_d(
                prediction_path,
                output_root / "runs",
                run_id=ingest_id,
                model_version=active_version,
            )
            result.update(
                status="COMPLETED",
                predictionPath=str(prediction_path),
                reportPath=str(output_root / "runs" / ingest_id / "module-d" / "reports" / "final_report.json"),
            )
    elif inspection.label_mode == "UNLABELED":
        if model_artifact is None:
            active = ModelRegistry(output_root / "models").resolve_active()
            if active is None:
                result["status"] = "READY_FOR_PREDICTION"
                return result
            active_version = str(active["modelVersion"])
            model_artifact = (
                output_root
                / "models"
                / "versions"
                / active_version
                / "churn_pipeline.joblib"
            )
        _, metadata = load_model_artifact(model_artifact)
        model_version = str(metadata["modelVersion"])
        run_module_c(
            input_csv,
            model_artifact,
            output_root / "runs",
            run_id=ingest_id,
            expected_model_version=model_version,
            storage=storage,
        )
        prediction_path = output_root / "runs" / ingest_id / "module-c" / "details" / "prediction_detail.csv"
        run_module_d(
            prediction_path,
            output_root / "runs",
            run_id=ingest_id,
            model_version=model_version,
            storage=storage,
        )
        result.update(
            status="PREDICTED",
            modelVersion=model_version,
            predictionPath=str(prediction_path),
            reportPath=str(output_root / "runs" / ingest_id / "module-d" / "reports" / "final_report.json"),
        )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingest an immutable labeled or unlabeled CSV dataset")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--ingest-id", required=True)
    parser.add_argument("--dataset-version")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--no-auto-retrain", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = ingest_csv(
        args.input, args.output_root, ingest_id=args.ingest_id,
        dataset_version=args.dataset_version, model_artifact=args.model,
        auto_retrain=not args.no_auto_retrain,
    )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
