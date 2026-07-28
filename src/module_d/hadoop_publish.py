from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from src.common.io_utils import validate_identifier, write_json_atomic
from src.common.streaming_protocol import decode_record


def publish_d_report(
    tagged_stream: TextIO,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
    expected_tag: str,
    filename: str,
    job_id: str,
) -> dict[str, Any]:
    """Trich report duy nhat tu part-r-* cua mot Hadoop job Module D."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"D report output da ton tai: {output_dir}")
    reports: list[dict[str, Any]] = []
    for line in tagged_stream:
        if not line.strip():
            continue
        tag, payload = decode_record(line)
        if tag == expected_tag:
            reports.append(payload)
    if len(reports) != 1:
        raise RuntimeError(
            f"{expected_tag} can dung mot report, nhan {len(reports)}"
        )
    report = reports[0]
    if report.get("runId") != run_id:
        raise ValueError(f"{expected_tag} co runId khac yeu cau")
    if report.get("modelVersion") != model_version:
        raise ValueError(f"{expected_tag} co modelVersion khac yeu cau")
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / filename, report)
    write_json_atomic(
        output_dir / "manifest.json",
        {
            "jobId": job_id,
            "jobName": expected_tag,
            "status": "SUCCESS",
            "executionMode": "HADOOP_STREAMING",
            "runId": run_id,
            "modelVersion": model_version,
            "output": str((output_dir / filename).resolve()),
        },
    )
    (output_dir / "_SUCCESS").touch()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish report Module D")
    parser.add_argument("--tagged", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    parser.add_argument("--expected-tag", required=True)
    parser.add_argument("--filename", required=True)
    parser.add_argument("--job-id", required=True)
    args = parser.parse_args(argv)
    with args.tagged.open("r", encoding="utf-8") as stream:
        result = publish_d_report(
            stream,
            args.output_dir,
            run_id=args.run_id,
            model_version=args.model_version,
            expected_tag=args.expected_tag,
            filename=args.filename,
            job_id=args.job_id,
        )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
