from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.storage.factory import create_storage_backend
from src.storage.local_filesystem import LocalFilesystemStorage


class StorageFactoryTest(unittest.TestCase):
    def test_local_config_creates_local_filesystem_storage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config_path = Path(temporary) / "storage.json"
            storage_root = Path(temporary) / "dfs-simulation"
            config_path.write_text(
                json.dumps(
                    {
                        "backend": "local-filesystem",
                        "localFilesystem": {"root": str(storage_root)},
                    }
                ),
                encoding="utf-8",
            )

            storage = create_storage_backend(config_path)

            self.assertIsInstance(storage, LocalFilesystemStorage)
            self.assertEqual(storage.root.uri, str(storage_root.resolve()))

    def test_unknown_backend_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config_path = Path(temporary) / "storage.json"
            config_path.write_text(
                json.dumps({"backend": "unknown"}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Unsupported storage backend"):
                create_storage_backend(config_path)


if __name__ == "__main__":
    unittest.main()
