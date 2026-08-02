from __future__ import annotations

import hashlib
import shutil
import tempfile
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Any

from src.execution.bounded_buffer import BoundedMapOutputBuffer, Combiner
from src.execution.counters import LocalMapReduceCounters
from src.execution.job_contract import LocalMapReduceConfig
from src.execution.spill import SpillRecord, merge_spills


Mapper = Callable[[Any], Iterable[tuple[str, Any]]]
Reducer = Callable[[str, Iterable[Any]], Iterable[Any]]
Partitioner = Callable[[str, int], int]
OutputWriter = Callable[[Any], None]


@dataclass(frozen=True)
class LocalMapReduceResult:
    counters: dict[str, Any]


def stable_partition(key: str, partition_count: int) -> int:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % partition_count


def run_local_mapreduce(
    input_records: Iterable[Any],
    *,
    mapper: Mapper,
    reducer: Reducer,
    output_writer: OutputWriter,
    config: LocalMapReduceConfig | None = None,
    combiner: Combiner | None = None,
    partitioner: Partitioner = stable_partition,
) -> LocalMapReduceResult:
    """Run local MapReduce without materializing mapper or reducer output lists."""

    actual_config = config or LocalMapReduceConfig()
    spill_root = actual_config.spill_directory or Path(tempfile.gettempdir())
    spill_root.mkdir(parents=True, exist_ok=True)
    job_directory = spill_root / f"local-mapreduce-{uuid.uuid4().hex}"
    job_directory.mkdir()
    counters = LocalMapReduceCounters(
        partition_records={
            partition: 0 for partition in range(actual_config.partition_count)
        }
    )
    buffer = BoundedMapOutputBuffer(
        actual_config,
        job_directory,
        counters,
        combiner=combiner,
    )
    sequence = 0
    try:
        for source in input_records:
            counters.input_records += 1
            for key, value in mapper(source):
                normalized_key = str(key)
                partition = partitioner(
                    normalized_key, actual_config.partition_count
                )
                if not 0 <= partition < actual_config.partition_count:
                    raise ValueError(
                        f"partitioner returned {partition}; expected range "
                        f"0..{actual_config.partition_count - 1}"
                    )
                counters.map_output_records += 1
                counters.partition_records[partition] += 1
                buffer.add(
                    SpillRecord(
                        key=normalized_key,
                        value=value,
                        sequence=sequence,
                        partition=partition,
                    )
                )
                sequence += 1
        buffer.flush()
        for partition in range(actual_config.partition_count):
            merged = merge_spills(buffer.spills[partition])
            try:
                for key, group in groupby(merged, key=lambda item: item.key):
                    counters.reducer_input_groups += 1
                    values: Iterator[Any] = (record.value for record in group)
                    for output in reducer(key, values):
                        output_writer(output)
                        counters.reducer_output_records += 1
            finally:
                merged.close()
        return LocalMapReduceResult(counters=counters.as_dict())
    finally:
        shutil.rmtree(job_directory, ignore_errors=True)
