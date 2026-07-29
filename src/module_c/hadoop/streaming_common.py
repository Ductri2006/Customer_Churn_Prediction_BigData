from __future__ import annotations

import csv
import json
import os
import sys
from typing import Any


def required_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        raise RuntimeError(f"Required Hadoop Streaming environment variable is missing: {name}")
    return value


def emit(key: str, value: Any) -> None:
    sys.stdout.write(
        f"{key}\t{json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)}\n"
    )


def parse_key_value(line: str) -> tuple[str, str]:
    key, separator, value = line.rstrip("\n").partition("\t")
    if not separator:
        raise ValueError("Streaming record is missing the tab separator")
    return key, value


def parse_csv_record(line: str, header: list[str]) -> dict[str, str] | None:
    text = line.rstrip("\r\n")
    if not text.strip():
        return None
    fields = next(csv.reader([text]))
    if fields == header:
        return None
    if len(fields) != len(header):
        raise ValueError(
            f"CSV row has {len(fields)} fields; expected {len(header)}"
        )
    return dict(zip(header, fields, strict=True))


def parse_json_value(value: str) -> Any:
    return json.loads(value)


def write_error(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
