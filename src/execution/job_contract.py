from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LocalMapReduceConfig:
    """Memory and shuffle contract for one local MapReduce job."""

    max_records: int = 2048
    max_bytes: int = 8 * 1024 * 1024
    spill_directory: Path | None = None
    mapper_task_count: int = 3
    partition_count: int = 1
    combiner_enabled: bool = True

    def __post_init__(self) -> None:
        if self.max_records < 1:
            raise ValueError("max_records must be at least 1")
        if self.max_bytes < 1:
            raise ValueError("max_bytes must be at least 1")
        if self.mapper_task_count < 1:
            raise ValueError("mapper_task_count must be at least 1")
        if self.partition_count < 1:
            raise ValueError("partition_count must be at least 1")
