from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LocalMapReduceCounters:
    input_records: int = 0
    map_output_records: int = 0
    buffered_records: int = 0
    buffered_bytes: int = 0
    flush_count: int = 0
    spill_count: int = 0
    mapper_task_records: dict[int, int] = field(default_factory=dict)
    partition_records: dict[int, int] = field(default_factory=dict)
    combine_input_records: int = 0
    combine_output_records: int = 0
    reducer_input_groups: int = 0
    reducer_output_records: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "inputRecords": self.input_records,
            "mapOutputRecords": self.map_output_records,
            "bufferedRecords": self.buffered_records,
            "bufferedBytes": self.buffered_bytes,
            "flushCount": self.flush_count,
            "spillCount": self.spill_count,
            "mapperTasks": len(self.mapper_task_records),
            "mapperTaskRecords": {
                str(key): value for key, value in sorted(self.mapper_task_records.items())
            },
            "partitionRecords": {
                str(key): value for key, value in sorted(self.partition_records.items())
            },
            "combineInputRecords": self.combine_input_records,
            "combineOutputRecords": self.combine_output_records,
            "reducerInputGroups": self.reducer_input_groups,
            "reducerOutputRecords": self.reducer_output_records,
        }
