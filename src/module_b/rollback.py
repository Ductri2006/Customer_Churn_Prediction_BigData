from __future__ import annotations

from pathlib import Path
from typing import Any

from src.module_b.model_registry import ModelRegistry


def rollback_model(models_root: Path, model_version: str) -> dict[str, Any]:
    return ModelRegistry(models_root).rollback(model_version)
