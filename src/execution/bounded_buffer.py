from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from src.execution.counters import LocalMapReduceCounters
from src.execution.job_contract import LocalMapReduceConfig
from src.execution.spill import SpillRecord, encoded_size, write_spill


Combiner = Callable[[str, Iterable[object]], Iterable[object]]


class BoundedMapOutputBuffer:
    """Buffer map output in bounded RAM and spill sorted partitions to disk."""

    def __init__(
        self,
        config: LocalMapReduceConfig,
        job_directory: Path,
        counters: LocalMapReduceCounters,
        *,
        combiner: Combiner | None = None,
    ) -> None:
        self.config = config
        self.job_directory = job_directory
        self.counters = counters
        self.combiner = combiner if config.combiner_enabled else None
        self.records: list[SpillRecord] = []
        self.bytes = 0
        self.spills: dict[int, list[Path]] = {
            partition: [] for partition in range(config.partition_count)
        }

    def add(self, record: SpillRecord) -> None:
        size = encoded_size(record)
        if size > self.config.max_bytes:
            self.flush()
            self._spill_records([record])
            return
        if self.records and (
            len(self.records) >= self.config.max_records
            or self.bytes + size > self.config.max_bytes
        ):
            self.flush()
        self.records.append(record)
        self.bytes += size
        self.counters.buffered_records = max(
            self.counters.buffered_records, len(self.records)
        )
        self.counters.buffered_bytes = max(self.counters.buffered_bytes, self.bytes)

    def flush(self) -> None:
        if not self.records:
            return
        records = self.records
        self.records = []
        self.bytes = 0
        self.counters.flush_count += 1
        self._spill_records(records)

    def _spill_records(self, records: list[SpillRecord]) -> None:
        by_partition: dict[int, list[SpillRecord]] = {}
        for record in records:
            by_partition.setdefault(record.partition, []).append(record)
        spill_index = self.counters.spill_count
        for partition, partition_records in sorted(by_partition.items()):
            partition_records.sort(key=lambda item: (item.key, item.sequence))
            output_records = partition_records
            if self.combiner is not None:
                output_records = self._combine(partition_records)
            path = self.job_directory / (
                f"spill-{spill_index:08d}-partition-{partition:05d}.jsonl"
            )
            write_spill(path, output_records)
            self.spills[partition].append(path)
        self.counters.spill_count += 1

    def _combine(self, records: list[SpillRecord]) -> list[SpillRecord]:
        combined: list[SpillRecord] = []
        index = 0
        while index < len(records):
            end = index + 1
            key = records[index].key
            while end < len(records) and records[end].key == key:
                end += 1
            group = records[index:end]
            self.counters.combine_input_records += len(group)
            values = self.combiner(key, (record.value for record in group))
            for offset, value in enumerate(values):
                combined.append(
                    SpillRecord(
                        key=key,
                        value=value,
                        sequence=group[0].sequence + offset,
                        partition=group[0].partition,
                    )
                )
                self.counters.combine_output_records += 1
            index = end
        combined.sort(key=lambda item: (item.key, item.sequence))
        return combined
