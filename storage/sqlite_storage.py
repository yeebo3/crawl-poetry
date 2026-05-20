from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from models import PoemRecord
from storage.base import BaseStorage
from utils import ensure_parent, stable_record_id


class SQLiteStorage(BaseStorage):
    def __init__(self, sqlite_path: str) -> None:
        ensure_parent(sqlite_path)
        self.path = Path(sqlite_path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_schema()

    def upsert(self, record: PoemRecord) -> None:
        record_id = stable_record_id(record.title, record.author, record.dynasty)
        payload = record.to_dict()
        with self._lock:
            self.conn.execute(
                """
                INSERT INTO poems (
                    record_id, title, author, dynasty, content, annotation, translation, analysis, source_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(record_id) DO UPDATE SET
                    title=excluded.title,
                    author=excluded.author,
                    dynasty=excluded.dynasty,
                    content=excluded.content,
                    annotation=excluded.annotation,
                    translation=excluded.translation,
                    analysis=excluded.analysis,
                    source_json=excluded.source_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    record_id,
                    payload["title"],
                    payload["author"],
                    payload["dynasty"],
                    payload["content"],
                    payload["annotation"],
                    payload["translation"],
                    payload["analysis"],
                    json.dumps(payload["source"], ensure_ascii=False),
                ),
            )
            self.conn.commit()

    def fetch_all_records(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT title, author, dynasty, content, annotation, translation, analysis, source_json
                FROM poems
                ORDER BY updated_at ASC
                """
            ).fetchall()
        return [
            {
                "title": row["title"],
                "author": row["author"],
                "dynasty": row["dynasty"],
                "content": row["content"],
                "annotation": row["annotation"],
                "translation": row["translation"],
                "analysis": row["analysis"],
                "source": json.loads(row["source_json"]),
            }
            for row in rows
        ]

    def export_jsonl(self, output_path: str) -> None:
        ensure_parent(output_path)
        with open(output_path, "w", encoding="utf-8") as handle:
            for record in self.fetch_all_records():
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def close(self) -> None:
        with self._lock:
            self.conn.commit()
            self.conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS poems (
                    record_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    author TEXT,
                    dynasty TEXT,
                    content TEXT,
                    annotation TEXT,
                    translation TEXT,
                    analysis TEXT,
                    source_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self.conn.commit()
