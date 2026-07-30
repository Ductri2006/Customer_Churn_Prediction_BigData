from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from typing import Any, TextIO


class StreamingProtocolError(ValueError):
    """Loi khi dong JSON Lines khong dung hop dong Hadoop Streaming."""


def encode_record(key: str, payload: Mapping[str, Any]) -> str:
    """Ma hoa mot record thanh ``key<TAB>json`` UTF-8.

    Hadoop tach key va value bang tab truoc khi shuffle. JSON duoc viet tren
    mot dong duy nhat de mapper/reducer co the doc lai bang stdin.
    """

    if not isinstance(key, str) or not key.strip():
        raise StreamingProtocolError("Streaming key phai la chuoi khong rong")
    if not isinstance(payload, Mapping):
        raise StreamingProtocolError("Streaming payload phai la JSON object")
    value = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"{key}\t{value}"


def decode_record(line: str) -> tuple[str, dict[str, Any]]:
    """Giai ma mot dong streaming va bao loi ro rang neu dong bi hong."""

    text = line.rstrip("\r\n")
    if "\t" not in text:
        raise StreamingProtocolError("Record phai co key va JSON ngan cach bang tab")
    key, encoded = text.split("\t", 1)
    if not key.strip() or not encoded.strip():
        raise StreamingProtocolError("Record khong duoc thieu key hoac payload")
    try:
        payload = json.loads(encoded)
    except json.JSONDecodeError as error:
        raise StreamingProtocolError(f"Payload khong phai JSON hop le: {error}") from error
    if not isinstance(payload, dict):
        raise StreamingProtocolError("Payload streaming phai la JSON object")
    return key, payload


def write_record(
    key: str,
    payload: Mapping[str, Any],
    *,
    stream: TextIO | None = None,
) -> None:
    """Ghi duy nhat mot record ra stdout (hoac stream duoc truyen vao)."""

    target = stream or sys.stdout
    target.write(encode_record(key, payload))
    target.write("\n")
