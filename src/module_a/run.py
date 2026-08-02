from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import (
    storage_backend_for_root,
    validate_identifier,
    write_json_atomic,
)
from src.module_a.jobs.jt_a1_validate_clean.driver import run_a1
from src.module_a.jobs.jt_a2_train_test_split.driver import run_a2
from src.module_a.jobs.jt_a3_quality_report.driver import run_a3
from src.storage.base import StorageBackend


def _copy_file(source: Path, destination: Path) -> None:
    """Sao chep mot output da hoan tat vao cau truc publish de doc."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def run_module_a(
    input_csv: Path,
    output_root: Path,
    *,
    run_id: str,
    test_percentage: int = 20,
    storage: StorageBackend | None = None,
) -> dict[str, Any]:
    """Chay A1 -> A2 -> A3 va chi publish khi ca ba job thanh cong.

    Trong luc xu ly, moi job ghi vao thu muc staging rieng. Nguoi dung se
    khong nhin thay mot Module A dang chay do dang; thu muc chinh chi xuat
    hien sau khi A3 da doi soat tat ca bo dem.
    """

    validate_identifier(run_id, "run_id")
    if not input_csv.is_file():
        raise FileNotFoundError(f"Khong tim thay CSV dau vao: {input_csv}")
    if not 1 <= test_percentage <= 99:
        raise ValueError("test_percentage phai nam trong khoang 1..99")

    backend, output_location = storage_backend_for_root(output_root, storage)
    run_root = backend.join(output_location, run_id)
    destination = backend.join(run_root, "module-a")
    if backend.exists(destination):
        raise FileExistsError(f"Module A cua run da ton tai: {destination}")

    staging_area = backend.create_staging(
        run_root,
        prefix=".module-a.",
        suffix=".staging",
    )
    staging = staging_area.local_path

    try:
        stage_root = staging / "stage"
        a1_dir = stage_root / "a1"
        a2_dir = stage_root / "a2"
        a3_dir = stage_root / "a3"

        a1_manifest = run_a1(input_csv, a1_dir, run_id=run_id)
        a2_manifest = run_a2(
            a1_dir / "valid.csv",
            a2_dir,
            run_id=run_id,
            test_percentage=test_percentage,
        )
        quality_report = run_a3(
            a1_dir / "manifest.json",
            a2_dir / "manifest.json",
            a3_dir,
            run_id=run_id,
        )

        # Cac thu muc con ben duoi la hop dong DFS ben vung. Thu muc stage
        # chi phuc vu trao doi noi bo giua A1 -> A2 -> A3 va se bi xoa truoc
        # khi publish de khong tao them ban sao sau moi logical job.
        _copy_file(a1_dir / "valid.csv", staging / "valid" / "valid.csv")
        _copy_file(
            a1_dir / "rejected.csv", staging / "rejected" / "rejected.csv"
        )
        _copy_file(a2_dir / "train.csv", staging / "train" / "train.csv")
        _copy_file(a2_dir / "test.csv", staging / "test" / "test.csv")
        _copy_file(
            a3_dir / "cleaning_report.json",
            staging / "quality" / "cleaning_report.json",
        )
        _copy_file(
            a1_dir / "manifest.json",
            staging / "manifests" / "a1_manifest.json",
        )
        _copy_file(
            a2_dir / "manifest.json",
            staging / "manifests" / "a2_manifest.json",
        )
        _copy_file(
            a3_dir / "manifest.json",
            staging / "manifests" / "a3_manifest.json",
        )

        summary: dict[str, Any] = {
            **quality_report,
            "jobs": {"A1": "SUCCESS", "A2": "SUCCESS", "A3": "SUCCESS"},
            "outputs": {
                "valid": f"{run_id}/module-a/valid/valid.csv",
                "train": f"{run_id}/module-a/train/train.csv",
                "test": f"{run_id}/module-a/test/test.csv",
                "rejected": f"{run_id}/module-a/rejected/rejected.csv",
                "quality": (
                    f"{run_id}/module-a/quality/cleaning_report.json"
                ),
            },
        }
        write_json_atomic(
            staging / "manifests" / "module_a_manifest.json", summary
        )
        shutil.rmtree(stage_root)
        backend.mark_success(staging_area)
        published = backend.publish(staging_area, destination)
    except BaseException:
        backend.cleanup(staging_area)
        raise

    summary["publishedModulePath"] = published.uri
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Module A: validate, chia TRAIN/TEST va tao bao cao chat luong."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--test-percentage", type=int, default=20)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    summary = run_module_a(
        args.input,
        args.output_root,
        run_id=args.run_id,
        test_percentage=args.test_percentage,
    )
    json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
