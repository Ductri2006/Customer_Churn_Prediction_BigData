"""Immutable CSV ingestion and labeled/unlabeled routing."""

from pathlib import Path
from typing import Any


def ingest_csv(input_csv: Path, output_root: Path, **kwargs: Any) -> dict[str, Any]:
    """Import lazily so ``python -m src.ingestion.orchestrator`` stays warning-free."""

    from src.ingestion.orchestrator import ingest_csv as run_ingest

    return run_ingest(input_csv, output_root, **kwargs)

__all__ = ["ingest_csv"]
