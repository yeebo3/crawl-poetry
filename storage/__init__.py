"""Storage backends."""

from __future__ import annotations

from storage.base import BaseStorage
from storage.json_storage import JsonStorage
from storage.sqlite_storage import SQLiteStorage


class CompositeStorage(BaseStorage):
    def __init__(self, backends: list[BaseStorage]) -> None:
        self.backends = backends

    def upsert(self, record):
        for backend in self.backends:
            backend.upsert(record)

    def fetch_all_records(self) -> list[dict]:
        if not self.backends:
            return []
        return self.backends[-1].fetch_all_records()

    def export_jsonl(self, output_path: str) -> None:
        if not self.backends:
            return
        self.backends[0].export_jsonl(output_path)

    def close(self) -> None:
        for backend in self.backends:
            backend.close()


def create_storage(mode: str, *, json_dir: str, sqlite_path: str) -> BaseStorage:
    mode = mode.lower()
    if mode == "json":
        return JsonStorage(json_dir)
    if mode == "sqlite":
        return SQLiteStorage(sqlite_path)
    if mode == "both":
        return CompositeStorage([JsonStorage(json_dir), SQLiteStorage(sqlite_path)])
    raise ValueError(f"unsupported storage mode: {mode}")
