from __future__ import annotations

import heapq
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO


@dataclass(frozen=True)
class SpillRecord:
    key: str
    value: Any
    sequence: int
    partition: int


def encoded_size(record: SpillRecord) -> int:
    return len(_encode(record)) + 1


def _encode(record: SpillRecord) -> bytes:
    payload = {
        "key": record.key,
        "partition": record.partition,
        "sequence": record.sequence,
        "value": record.value,
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def write_spill(path: Path, records: Iterable[SpillRecord]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("wb") as handle:
        for record in records:
            handle.write(_encode(record))
            handle.write(b"\n")
            count += 1
    return count


def _read_one(handle: TextIO) -> SpillRecord | None:
    line = handle.readline()
    if not line:
        return None
    payload = json.loads(line)
    return SpillRecord(
        key=str(payload["key"]),
        value=payload["value"],
        sequence=int(payload["sequence"]),
        partition=int(payload["partition"]),
    )


def merge_spills(paths: Iterable[Path]) -> Iterator[SpillRecord]:
    """Stable k-way merge of already sorted spill files."""

    handles: list[TextIO] = []
    heap: list[tuple[str, int, int, SpillRecord]] = []
    try:
        for index, path in enumerate(paths):
            handle = path.open("r", encoding="utf-8", newline="\n")
            handles.append(handle)
            record = _read_one(handle)
            if record is not None:
                heapq.heappush(heap, (record.key, record.sequence, index, record))
        while heap:
            _, _, index, record = heapq.heappop(heap)
            yield record
            following = _read_one(handles[index])
            if following is not None:
                heapq.heappush(
                    heap,
                    (following.key, following.sequence, index, following),
                )
    finally:
        for handle in handles:
            handle.close()
