from __future__ import annotations

from pathlib import Path
from threading import RLock

from src.module_b.model_registry import ModelRegistry
from src.serving.prediction_service import PredictionService


class ActiveModelProvider:
    """Resolve active model for each request and cache by immutable version."""

    def __init__(self, models_root: Path, *, fallback_model: Path | None = None) -> None:
        self.registry = ModelRegistry(models_root)
        self.fallback_model = fallback_model
        self._cache: dict[str, PredictionService] = {}
        self._lock = RLock()

    def resolve(self) -> PredictionService | None:
        event = self.registry.resolve_active()
        if event is None:
            return PredictionService.from_artifact(self.fallback_model) if self.fallback_model else None
        version = str(event["modelVersion"])
        with self._lock:
            service = self._cache.get(version)
            if service is None:
                path = self.registry.model_directory(version) / "churn_pipeline.joblib"
                service = PredictionService.from_artifact(path)
                self._cache[version] = service
            return service
