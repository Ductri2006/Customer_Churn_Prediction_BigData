from __future__ import annotations

import json
import os
import sys


def main() -> int:
    header = os.environ["TRAIN_HEADER"]
    for line in sys.stdin:
        record = line.rstrip("\r\n")
        if not record or record == header:
            continue
        sys.stdout.write(
            "TRAIN\t"
            + json.dumps(record, ensure_ascii=False, separators=(",", ":"))
            + "\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
