from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from src.common.streaming_protocol import (
    StreamingProtocolError,
    decode_record,
    encode_record,
    write_record,
)


class StreamingProtocolTest(unittest.TestCase):
    def test_json_line_round_trip_preserves_unicode(self) -> None:
        line = encode_record("VALID", {"category": "Điện thoại"})

        key, payload = decode_record(line)

        self.assertEqual(key, "VALID")
        self.assertEqual(payload["category"], "Điện thoại")

    def test_malformed_line_is_rejected(self) -> None:
        with self.assertRaises(StreamingProtocolError):
            decode_record("not-a-tab-separated-record")

    def test_write_record_only_writes_machine_record_to_stdout(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            write_record("TEST", {"customerID": "c-1"})

        self.assertEqual(
            decode_record(output.getvalue().strip()),
            ("TEST", {"customerID": "c-1"}),
        )


if __name__ == "__main__":
    unittest.main()
