from __future__ import annotations

import argparse
import json
import logging
import re
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from config import CrawlConfig, SchedulerConfig
from crawler.site_baike import BaikeCrawler
from crawler.site_gushiwen import GushiwenCrawler
from pipeline.cleaner import DataCleaner
from pipeline.merger import MultiSourceMerger
from scheduler.batch_scheduler import BatchScheduler
from scheduler.state import SchedulerState
from storage import create_storage
from utils import sanitize_filename


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="古诗词 + 注释 + 赏析 高质量采集系统")
    parser.add_argument("--dynasty", default="", help="古诗文网朝代过滤，如：唐代")
    parser.add_argument("--author", action="append", default=[], help="古诗文网作者过滤，如：李白；可重复传入多个作者")
    parser.add_argument("--author-file", default="", help="每行一个作者名，支持批量抓取多个作者")
    parser.add_argument("--tag", default="", help="古诗文网题材过滤，如：思乡")
    parser.add_argument("--list-pages", type=int, default=1, help="抓取列表页数量")
    parser.add_argument("--crawl-all-pages", action="store_true", help="自动沿分页抓取某个过滤条件下的全部列表页")
    parser.add_argument("--urls-file", default="", help="每行一个诗文详情页 URL")
    parser.add_argument("--poem-url", action="append", default=[], help="直接指定详情页 URL，可重复传入")
    parser.add_argument("--max-items", type=int, default=None, help="最多保存多少首诗")
    parser.add_argument("--workers", type=int, default=4, help="并发抓取线程数")
    parser.add_argument("--storage", choices=["json", "sqlite", "both"], default="both")
    parser.add_argument("--json-dir", default="data/output/json_records")
    parser.add_argument("--sqlite-path", default="data/output/poetry.db")
    parser.add_argument("--checkpoint-path", default="data/checkpoints/scheduler.db")
    parser.add_argument("--force-reseed", action="store_true", help="重新将种子列表/详情任务置回 pending，适合从头重扫")
    parser.add_argument("--retry-failed", action="store_true", help="将历史 failed 任务重新置回 pending 后再继续跑")
    parser.add_argument("--export-json", default="", help="导出本次运行结果到单个 JSON 文件")
    parser.add_argument("--export-author-dir", default="", help="按作者名拆分导出 JSON 文件目录")
    parser.add_argument("--export-full-snapshot", action="store_true", help="导出基于当前存储全量快照，而不是仅本轮新增数据")
    parser.add_argument("--export-jsonl", default="", help="额外导出训练用 JSONL 文件")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--sleep-min", type=float, default=0.8)
    parser.add_argument("--sleep-max", type=float, default=1.8)
    parser.add_argument("--log-file", default="data/output/crawler.log", help="日志文件路径")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args()


def configure_logging(level: str, log_file: str) -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def load_seed_urls(urls_file: str, poem_urls: list[str]) -> list[str]:
    urls = [url.strip() for url in poem_urls if url.strip()]
    if urls_file:
        with open(urls_file, "r", encoding="utf-8") as handle:
            urls.extend(line.strip() for line in handle if line.strip())
    return list(dict.fromkeys(urls))


def load_authors(author_args: list[str], author_file: str) -> list[str]:
    authors: list[str] = []
    for raw in author_args:
        authors.extend(_split_authors(raw))
    if author_file:
        with open(author_file, "r", encoding="utf-8") as handle:
            for line in handle:
                authors.extend(_split_authors(line))
    return list(dict.fromkeys(author for author in authors if author))


def _split_authors(raw: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,\n，]+", raw or "") if part.strip()]


def build_run_json_path(export_json: str) -> str:
    if export_json:
        return export_json
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"data/output/runs/run_{timestamp}.json"


def build_filter_meta(args: argparse.Namespace, authors: list[str]) -> dict[str, object]:
    return {
        "dynasty": args.dynasty,
        "author": authors[0] if len(authors) == 1 else "",
        "authors": authors,
        "author_file": args.author_file,
        "tag": args.tag,
        "list_pages": args.list_pages,
        "crawl_all_pages": args.crawl_all_pages,
        "max_items": args.max_items,
    }


def group_records_by_author(records: list[dict]) -> OrderedDict[str, list[dict]]:
    grouped: OrderedDict[str, list[dict]] = OrderedDict()
    for record in records:
        author = str(record.get("author", "")).strip() or "佚名"
        grouped.setdefault(author, []).append(record)
    return grouped


def export_run_json(
    output_path: str,
    records: list[dict],
    args: argparse.Namespace,
    summary: dict[str, int],
    authors: list[str],
) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    grouped_records = group_records_by_author(records)
    payload = {
        "meta": {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "filters": build_filter_meta(args, authors),
            "summary": summary,
            "grouped_counts_by_author": {author: len(items) for author, items in grouped_records.items()},
        },
        "records": records,
    }
    temp_path = path.with_suffix(f"{path.suffix}.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(path)


def export_author_grouped_json(
    output_dir: str,
    records: list[dict],
    args: argparse.Namespace,
    summary: dict[str, int],
    authors: list[str],
) -> None:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    for author, items in group_records_by_author(records).items():
        payload = {
            "meta": {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "filters": {
                    **build_filter_meta(args, authors),
                    "author": author,
                    "authors": [author],
                },
                "summary": {
                    **summary,
                    "saved_for_author": len(items),
                },
            },
            "records": items,
        }
        output_path = root / f"{sanitize_filename(author)}.json"
        temp_path = output_path.with_suffix(f"{output_path.suffix}.tmp")
        temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(output_path)


def current_export_records(storage, saved_records: list[dict], export_full_snapshot: bool) -> list[dict]:
    if export_full_snapshot:
        return storage.fetch_all_records()
    return list(saved_records)


def main() -> None:
    args = parse_args()
    configure_logging(args.log_level, args.log_file)

    crawl_config = CrawlConfig(
        timeout=args.timeout,
        retries=args.retries,
        sleep_min=args.sleep_min,
        sleep_max=args.sleep_max,
    )
    scheduler_config = SchedulerConfig(
        workers=args.workers,
        checkpoint_path=args.checkpoint_path,
    )

    storage = create_storage(args.storage, json_dir=args.json_dir, sqlite_path=args.sqlite_path)
    state = SchedulerState(scheduler_config.checkpoint_path)
    scheduler = BatchScheduler(
        state=state,
        gushiwen=GushiwenCrawler(crawl_config),
        baike=BaikeCrawler(crawl_config),
        merger=MultiSourceMerger(),
        cleaner=DataCleaner(),
        storage=storage,
        workers=scheduler_config.workers,
        max_attempts=scheduler_config.max_attempts,
    )

    manual_urls = load_seed_urls(args.urls_file, args.poem_url)
    authors = load_authors(args.author, args.author_file)
    if manual_urls:
        scheduler.seed_urls(manual_urls, force_pending=args.force_reseed)
    elif args.dynasty or authors or args.tag:
        if authors:
            for author in authors:
                scheduler.seed_filters(
                    dynasty=args.dynasty,
                    author=author,
                    tag=args.tag,
                    pages=1 if args.crawl_all_pages else args.list_pages,
                    crawl_all_pages=args.crawl_all_pages,
                    force_pending=args.force_reseed,
                )
        else:
            scheduler.seed_filters(
                dynasty=args.dynasty,
                author="",
                tag=args.tag,
                pages=1 if args.crawl_all_pages else args.list_pages,
                crawl_all_pages=args.crawl_all_pages,
                force_pending=args.force_reseed,
            )
    else:
        raise SystemExit("请至少提供 --urls-file / --poem-url 或一个过滤条件（--dynasty / --author / --author-file / --tag）。")

    run_json_path = args.export_json.strip()
    export_author_dir = args.export_author_dir.strip()
    initial_records = current_export_records(storage, [], args.export_full_snapshot)
    if run_json_path:
        export_run_json(run_json_path, initial_records, args, {"saved": 0, **state.stats()}, authors)
    if export_author_dir:
        export_author_grouped_json(export_author_dir, initial_records, args, {"saved": 0, **state.stats()}, authors)
    if run_json_path or export_author_dir:
        scheduler.progress_callback = (
            lambda records, summary: _handle_progress_export(
                run_json_path=run_json_path,
                export_author_dir=export_author_dir,
                records=current_export_records(storage, records, args.export_full_snapshot),
                args=args,
                summary=summary,
                authors=authors,
            )
        )

    try:
        summary = scheduler.run(max_items=args.max_items, retry_failed=args.retry_failed)
        export_records = current_export_records(storage, scheduler.saved_records, args.export_full_snapshot)
        if run_json_path:
            export_run_json(run_json_path, export_records, args, summary, authors)
        elif export_records:
            export_run_json(build_run_json_path(args.export_json), export_records, args, summary, authors)
        if export_author_dir:
            export_author_grouped_json(export_author_dir, export_records, args, summary, authors)
        if args.export_jsonl:
            storage.export_jsonl(args.export_jsonl)
        logging.getLogger(__name__).info("Finished: %s", summary)
        print(summary)
    finally:
        scheduler.close()


def _handle_progress_export(
    *,
    run_json_path: str,
    export_author_dir: str,
    records: list[dict],
    args: argparse.Namespace,
    summary: dict[str, int],
    authors: list[str],
) -> None:
    if run_json_path:
        export_run_json(run_json_path, records, args, summary, authors)
    if export_author_dir:
        export_author_grouped_json(export_author_dir, records, args, summary, authors)


if __name__ == "__main__":
    main()
