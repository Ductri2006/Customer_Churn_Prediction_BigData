from __future__ import annotations

import json
import sys

from src.module_c.hadoop.streaming_common import emit, parse_key_value, write_error


def main() -> int:
    current_key: str | None = None
    values: list[dict] = []

    def flush(key: str | None, grouped: list[dict]) -> None:
        if key is None:
            return
        record_type, _, _ = key.partition("|")
        if record_type == "SCORED":
            for index, record in enumerate(grouped):
                if index == 0:
                    record.pop("_rawRecord", None)
                    emit("SCORED", record)
                    continue
                duplicate = {
                    "runId": record["runId"],
                    "modelVersion": record["modelVersion"],
                    "processedAt": record["processedAt"],
                    "sourceFile": record["sourceFile"],
                    "rowNumber": int(record.get("_rowNumber", -1)),
                    "customerID": record["customerID"],
                    "errorReason": "duplicate customerID in batch",
                    "rawRecord": record.get("_rawRecord", "{}"),
                }
                emit("REJECTED", duplicate)
        elif record_type == "REJECTED":
            for record in grouped:
                emit("REJECTED", record)
        elif record_type == "COUNTER":
            emit(
                "COUNTER",
                {"name": key.split("|", 1)[1], "value": sum(int(v) for v in grouped)},
            )
        else:
            raise ValueError(f"Unsupported JT-C1 key: {key!r}")

    for line in sys.stdin:
        key, raw_value = parse_key_value(line)
        value = json.loads(raw_value)
        if current_key is None:
            current_key = key
        if key != current_key:
            flush(current_key, values)
            current_key = key
            values = []
        values.append(value)
    flush(current_key, values)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        write_error(f"JT-C1 reducer failed: {exc}")
        raise
