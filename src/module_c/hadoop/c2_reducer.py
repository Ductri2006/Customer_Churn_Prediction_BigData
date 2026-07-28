from __future__ import annotations

import json
import sys

from src.module_c.hadoop.streaming_common import emit, parse_key_value


def main() -> int:
    current_key: str | None = None
    values: list[str] = []

    def flush(key: str | None, grouped: list[str]) -> None:
        if key is None:
            return
        group, _, label = key.partition("|")
        if group in {"RESULT", "RISK"}:
            emit(group, {"label": label, "count": sum(int(v) for v in grouped)})
        elif group == "DETAIL":
            for value in grouped:
                emit("DETAIL", json.loads(value))
        else:
            raise ValueError(f"Unsupported JT-C2 key: {key!r}")

    for line in sys.stdin:
        key, value = parse_key_value(line)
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
    raise SystemExit(main())
