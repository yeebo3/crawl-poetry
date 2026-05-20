from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from models import Job
from utils import ensure_parent


class SchedulerState:
    def __init__(self, db_path: str) -> None:
        ensure_parent(db_path)
        self.path = Path(db_path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_schema()

    def reset_in_progress(self, *, retry_failed: bool = False) -> None:
        with self._lock:
            self.conn.execute("UPDATE jobs SET status='pending' WHERE status='in_progress'")
            if retry_failed:
                self.conn.execute("UPDATE jobs SET status='pending', last_error='' WHERE status='failed'")
            self.conn.commit()

    def add_job(
        self,
        url: str,
        site: str,
        job_type: str,
        meta: dict | None = None,
        *,
        force_pending: bool = False,
    ) -> None:
        payload = json.dumps(meta or {}, ensure_ascii=False)
        with self._lock:
            self.conn.execute(
                """
                INSERT INTO jobs (url, site, job_type, status, attempts, meta_json)
                VALUES (?, ?, ?, 'pending', 0, ?)
                ON CONFLICT(url) DO UPDATE SET
                    site=excluded.site,
                    job_type=excluded.job_type,
                    meta_json=excluded.meta_json,
                    status=CASE
                        WHEN ? = 1 THEN 'pending'
                        WHEN jobs.status='failed' THEN 'pending'
                        ELSE jobs.status
                    END,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (url, site, job_type, payload, int(force_pending)),
            )
            self.conn.commit()

    def reserve_jobs(self, limit: int) -> list[Job]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT url, site, job_type, status, attempts, meta_json
                FROM jobs
                WHERE status='pending'
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            urls = [row["url"] for row in rows]
            if urls:
                self.conn.executemany(
                    "UPDATE jobs SET status='in_progress', attempts=attempts+1, updated_at=CURRENT_TIMESTAMP WHERE url=?",
                    [(url,) for url in urls],
                )
                self.conn.commit()
        return [
            Job(
                url=row["url"],
                site=row["site"],
                job_type=row["job_type"],
                status="in_progress",
                attempts=row["attempts"] + 1,
                meta=json.loads(row["meta_json"] or "{}"),
            )
            for row in rows
        ]

    def mark_done(self, url: str) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE jobs SET status='done', last_error='', updated_at=CURRENT_TIMESTAMP WHERE url=?",
                (url,),
            )
            self.conn.commit()

    def mark_retry(self, url: str, error: str) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE jobs SET status='pending', last_error=?, updated_at=CURRENT_TIMESTAMP WHERE url=?",
                (error, url),
            )
            self.conn.commit()

    def mark_failed(self, url: str, error: str) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE jobs SET status='failed', last_error=?, updated_at=CURRENT_TIMESTAMP WHERE url=?",
                (error, url),
            )
            self.conn.commit()

    def stats(self) -> dict[str, int]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT status, COUNT(1) AS total FROM jobs GROUP BY status"
            ).fetchall()
        return {row["status"]: row["total"] for row in rows}

    def close(self) -> None:
        with self._lock:
            self.conn.commit()
            self.conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    url TEXT PRIMARY KEY,
                    site TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    meta_json TEXT NOT NULL,
                    last_error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self.conn.commit()
