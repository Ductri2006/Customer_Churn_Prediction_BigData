from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from src.common.model_artifact import load_model_artifact
from src.common.io_utils import validate_identifier
from src.module_b.hadoop.train_reducer import ARTIFACT_FILES


def publish_artifacts(
    tagged_path: Path,
    output_dir: Path,
    *,
    model_version: str,
) -> dict:
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"Module B output already exists: {output_dir}")

    records: dict[str, bytes] = {}
    input_paths = (
        sorted(path for path in tagged_path.glob("part-*") if path.is_file())
        if tagged_path.is_dir()
        else [tagged_path]
    )
    for input_path in input_paths:
        with input_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                key, separator, raw_value = line.rstrip("\r\n").partition("\t")
                if not separator or not key.startswith("ARTIFACT|"):
                    raise ValueError("Malformed Module B Hadoop output")
                payload = json.loads(raw_value)
                filename = str(payload["filename"])
                if filename in records:
                    raise ValueError(f"Duplicate Module B artifact: {filename}")
                records[filename] = base64.b64decode(
                    payload["contentBase64"], validate=True
                )

    missing = sorted(set(ARTIFACT_FILES) - set(records))
    if missing:
        raise ValueError(f"Module B Hadoop output is incomplete: {missing}")

    output_dir.mkdir(parents=True)
    for filename in ARTIFACT_FILES:
        (output_dir / filename).write_bytes(records[filename])
    _, metadata = load_model_artifact(
        output_dir / "churn_pipeline.joblib",
        expected_model_version=model_version,
    )
    manifest = json.loads((output_dir / "model_manifest.json").read_text("utf-8"))
    if manifest["modelVersion"] != metadata["modelVersion"]:
        raise ValueError("Model artifact and manifest modelVersion mismatch")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Publish Module B artifacts emitted by Hadoop Streaming."
    )
    parser.add_argument("--tagged", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args()
    publish_artifacts(
        args.tagged,
        args.output_dir,
        model_version=args.model_version,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
