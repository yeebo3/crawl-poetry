from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable

from crawler.site_baike import BaikeCrawler
from crawler.site_gushiwen import GushiwenCrawler
from errors import CrawlError
from models import Job, PoemRecord
from pipeline.cleaner import DataCleaner
from pipeline.merger import MultiSourceMerger
from scheduler.state import SchedulerState
from storage.base import BaseStorage


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ProcessResult:
    saved: bool = False
    discovered: int = 0
    record: PoemRecord | None = None


class BatchScheduler:
    def __init__(
        self,
        *,
        state: SchedulerState,
        gushiwen: GushiwenCrawler,
        baike: BaikeCrawler,
        merger: MultiSourceMerger,
        cleaner: DataCleaner,
        storage: BaseStorage,
        workers: int = 4,
        max_attempts: int = 3,
        progress_callback: Callable[[list[dict[str, Any]], dict[str, int]], None] | None = None,
    ) -> None:
        self.state = state
        self.gushiwen = gushiwen
        self.baike = baike
        self.merger = merger
        self.cleaner = cleaner
        self.storage = storage
        self.workers = max(1, workers)
        self.max_attempts = max(1, max_attempts)
        self.saved_records: list[dict[str, Any]] = []
        self.progress_callback = progress_callback

    def seed_filters(
        self,
        *,
        dynasty: str = "",
        author: str = "",
        tag: str = "",
        pages: int = 1,
        crawl_all_pages: bool = False,
        force_pending: bool = False,
    ) -> None:
        for url in self.gushiwen.build_list_urls(dynasty=dynasty, author=author, tag=tag, pages=pages):
            self.state.add_job(
                url,
                site="gushiwen",
                job_type="list",
                meta={"seed": "filter", "crawl_all_pages": crawl_all_pages, "force_pending": force_pending},
                force_pending=force_pending,
            )

    def seed_urls(self, urls: list[str], *, force_pending: bool = False) -> None:
        for url in urls:
            self.state.add_job(
                url,
                site="gushiwen",
                job_type="detail",
                meta={"seed": "manual", "force_pending": force_pending},
                force_pending=force_pending,
            )

    def run(self, *, max_items: int | None = None, retry_failed: bool = False) -> dict[str, int]:
        self.state.reset_in_progress(retry_failed=retry_failed)
        self.saved_records = []
        saved = 0
        while True:
            if max_items is not None and saved >= max_items:
                break
            batch_size = self.workers
            jobs = self.state.reserve_jobs(batch_size)
            if not jobs:
                break
            with ThreadPoolExecutor(max_workers=min(self.workers, len(jobs))) as executor:
                future_map = {executor.submit(self._process_job, job): job for job in jobs}
                for future in as_completed(future_map):
                    job = future_map[future]
                    try:
                        result = future.result()
                        self.state.mark_done(job.url)
                        if result.saved:
                            saved += 1
                        if result.record is not None:
                            self.saved_records.append(result.record.to_dict())
                        self._emit_progress(saved)
                    except Exception as exc:  # noqa: BLE001
                        logger.exception("Job failed url=%s error=%s", job.url, exc)
                        if job.attempts >= self.max_attempts:
                            self.state.mark_failed(job.url, str(exc))
                        else:
                            self.state.mark_retry(job.url, str(exc))
                        self._emit_progress(saved)
        return {"saved": saved, **self.state.stats()}

    def close(self) -> None:
        self.state.close()
        self.storage.close()

    def _emit_progress(self, saved: int) -> None:
        if self.progress_callback is None:
            return
        self.progress_callback(self.saved_records, {"saved": saved, **self.state.stats()})

    def _process_job(self, job: Job) -> ProcessResult:
        if job.job_type == "list":
            poem_urls, next_url = self.gushiwen.discover_poem_urls(job.url)
            force_pending = bool(job.meta.get("force_pending"))
            for poem_url in poem_urls:
                self.state.add_job(
                    poem_url,
                    site="gushiwen",
                    job_type="detail",
                    meta={"from": job.url, "force_pending": force_pending},
                    force_pending=force_pending,
                )
            if next_url and job.meta.get("crawl_all_pages"):
                self.state.add_job(
                    next_url,
                    site="gushiwen",
                    job_type="list",
                    meta=dict(job.meta),
                    force_pending=force_pending,
                )
            logger.info("Discovered %s poem urls from %s", len(poem_urls), job.url)
            return ProcessResult(saved=False, discovered=len(poem_urls))

        if job.job_type != "detail":
            raise CrawlError(f"unsupported job type: {job.job_type}")

        primary = self.gushiwen.crawl_poem(job.url)
        supplement = None
        if self.merger.needs_supplement(primary):
            supplement = self.baike.fetch_poem(primary.title, primary.author, primary.dynasty)
        record = self.cleaner.clean_record(self.merger.merge(primary, supplement))
        if not self.cleaner.is_usable(record):
            raise CrawlError(f"record is not usable after cleaning: {record.title}")
        self.storage.upsert(record)
        logger.info(
            "Saved record title=%s author=%s sources=%s",
            record.title,
            record.author,
            ",".join(record.source),
        )
        return ProcessResult(saved=True, record=record)
