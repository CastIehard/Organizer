from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any


INDEX_VERSION = 1


@dataclass
class IndexEntry:
    original_path: str
    current_path: str
    status: str = "pending"
    old_name: str = ""
    new_name: str | None = None
    source: str | None = None
    attempts: int = 0
    error: str | None = None

    @classmethod
    def for_relative_path(cls, relative_path: str) -> "IndexEntry":
        return cls(
            original_path=relative_path,
            current_path=relative_path,
            old_name=Path(relative_path).name,
        )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "IndexEntry":
        return cls(
            original_path=str(raw["original_path"]),
            current_path=str(raw["current_path"]),
            status=str(raw.get("status", "pending")),
            old_name=str(raw.get("old_name") or Path(str(raw["original_path"])).name),
            new_name=raw.get("new_name"),
            source=raw.get("source"),
            attempts=int(raw.get("attempts", 0)),
            error=raw.get("error"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_path": self.original_path,
            "current_path": self.current_path,
            "status": self.status,
            "old_name": self.old_name,
            "new_name": self.new_name,
            "source": self.source,
            "attempts": self.attempts,
            "error": self.error,
        }


@dataclass
class IndexDocument:
    folder: Path
    entries: list[IndexEntry] = field(default_factory=list)
    version: int = INDEX_VERSION

    @classmethod
    def load(cls, index_path: Path, folder: Path) -> "IndexDocument":
        if not index_path.exists():
            return cls(folder=folder)

        with index_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)

        if not isinstance(raw, dict):
            raise ValueError("Index JSON must be an object.")

        entries = [
            IndexEntry.from_dict(item)
            for item in raw.get("entries", [])
            if isinstance(item, dict)
        ]
        return cls(
            folder=folder,
            entries=entries,
            version=int(raw.get("version", INDEX_VERSION)),
        )

    def save(self, index_path: Path) -> None:
        index_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.version,
            "folder": str(self.folder),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "entries": [entry.to_dict() for entry in self.entries],
        }
        temp_path = index_path.with_name(f"{index_path.name}.tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temp_path, index_path)

    def append_new_files(self, relative_paths: list[str]) -> int:
        known_paths = {
            known
            for entry in self.entries
            for known in (entry.original_path, entry.current_path)
        }
        added = 0
        for relative_path in relative_paths:
            if relative_path in known_paths:
                continue
            self.entries.append(IndexEntry.for_relative_path(relative_path))
            known_paths.add(relative_path)
            added += 1
        return added
