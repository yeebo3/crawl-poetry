from __future__ import annotations

import json
import threading
from pathlib import Path

from models import PoemRecord
from storage.base import BaseStorage
from utils import ensure_parent, stable_record_id


class JsonStorage(BaseStorage):
    def __init__(self, output_dir: str) -> None:
        self.root = Path(output_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        self._lock = threading.Lock()

    def upsert(self, record: PoemRecord) -> None:
        record_id = stable_record_id(record.title, record.author, record.dynasty)
        path = self.root / f"{record_id}.json"
        ensure_parent(path)
        with self._lock:
            path.write_text(json.dumps(record.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            self._write_index()

    def fetch_all_records(self) -> list[dict]:
        with self._lock:
            return [
                json.loads(path.read_text(encoding="utf-8"))
                for path in self._record_files()
            ]

    def export_jsonl(self, output_path: str) -> None:
        output = Path(output_path)
        ensure_parent(output)
        with self._lock:
            with output.open("w", encoding="utf-8") as handle:
                for path in self._record_files():
                    record = json.loads(path.read_text(encoding="utf-8"))
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def close(self) -> None:
        with self._lock:
            self._write_index()

    def _write_index(self) -> None:
        index = [path.name for path in self._record_files()]
        self.index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    def _record_files(self) -> list[Path]:
        return sorted(path for path in self.root.glob("*.json") if path.name != self.index_path.name)
