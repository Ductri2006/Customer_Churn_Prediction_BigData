from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.module_b.model_registry import ModelRegistry
from src.serving.model_provider import ActiveModelProvider


class ModelProviderTest(unittest.TestCase):
    def test_new_request_resolves_new_active_version_without_restart(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            models = Path(temporary)
            registry = ModelRegistry(models)
            for version in ("model-v1", "model-v2"):
                directory = registry.model_directory(version)
                directory.mkdir(parents=True)
                (directory / "churn_pipeline.joblib").touch()
                (directory / "_SUCCESS").touch()
            registry.append_event("PROMOTED", "model-v1")
            provider = ActiveModelProvider(models)
            with patch(
                "src.serving.model_provider.PredictionService.from_artifact",
                side_effect=lambda path: path.parent.name,
            ) as loader:
                self.assertEqual(provider.resolve(), "model-v1")
                self.assertEqual(provider.resolve(), "model-v1")
                registry.append_event("PROMOTED", "model-v2")
                self.assertEqual(provider.resolve(), "model-v2")
            self.assertEqual(loader.call_count, 2)


if __name__ == "__main__":
    unittest.main()
