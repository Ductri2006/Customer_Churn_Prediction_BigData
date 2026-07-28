from __future__ import annotations

import json
import sys

from src.module_c.hadoop.streaming_common import emit, parse_key_value


def main() -> int:
    current_key: str | None = None
    total = 0

    def flush(key: str | None, count: int) -> None:
        if key is not None:
            emit(key, count)

    for line in sys.stdin:
        key, raw_value = parse_key_value(line)
        if key.startswith("DETAIL|"):
            if current_key is not None:
                flush(current_key, total)
            current_key = None
            total = 0
            emit(key, json.loads(raw_value))
            continue
        if current_key is None:
            current_key = key
        if key != current_key:
            flush(current_key, total)
            current_key = key
            total = 0
        total += int(raw_value)
    flush(current_key, total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
