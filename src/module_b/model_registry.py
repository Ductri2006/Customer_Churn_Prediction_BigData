from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

from src.common.io_utils import read_json, write_json_atomic
from src.common.time_utils import utc_now_iso


ACTIVATION_EVENTS = {"PROMOTED", "ROLLED_BACK"}
EVENT_TYPES = {"CANDIDATE_CREATED", "PROMOTED", "REJECTED", "ROLLED_BACK"}


class ModelRegistry:
    """Append-only model registry; active model is resolved from completed events."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.versions = root / "versions"
        self.events = root / "registry" / "events"

    def model_directory(self, model_version: str) -> Path:
        return self.versions / model_version

    def append_event(
        self,
        event_type: str,
        model_version: str,
        *,
        dataset_version: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported registry event: {event_type}")
        generation = self._next_generation()
        event_id = f"{generation:020d}-{uuid.uuid4().hex}"
        staging = self.events / f".{event_id}.staging"
        destination = self.events / event_id
        staging.mkdir(parents=True)
        payload = {
            "eventType": event_type,
            "generation": generation,
            "eventId": event_id,
            "modelVersion": model_version,
            "datasetVersion": dataset_version,
            "createdAt": utc_now_iso(),
            "details": details or {},
        }
        write_json_atomic(staging / "event.json", payload)
        (staging / "_SUCCESS").touch()
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staging, destination)
        return payload

    def resolve_active(self) -> dict[str, Any] | None:
        for directory in reversed(self._completed_events()):
            event = read_json(directory / "event.json")
            if event.get("eventType") not in ACTIVATION_EVENTS:
                continue
            model = self.model_directory(str(event["modelVersion"]))
            if (model / "_SUCCESS").is_file():
                return event
        return None

    def rollback(self, model_version: str) -> dict[str, Any]:
        if not (self.model_directory(model_version) / "_SUCCESS").is_file():
            raise ValueError(f"cannot roll back to incomplete model {model_version}")
        return self.append_event("ROLLED_BACK", model_version)

    def _completed_events(self) -> list[Path]:
        if not self.events.is_dir():
            return []
        return sorted(
            directory
            for directory in self.events.iterdir()
            if directory.is_dir() and not directory.name.startswith(".") and (directory / "_SUCCESS").is_file()
        )

    def _next_generation(self) -> int:
        completed = self._completed_events()
        if not completed:
            return 1
        return max(int(path.name.split("-", 1)[0]) for path in completed) + 1
