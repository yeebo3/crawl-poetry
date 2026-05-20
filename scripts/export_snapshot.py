from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from storage.sqlite_storage import SQLiteStorage
from utils import sanitize_filename


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从 SQLite 导出全量诗词快照")
    parser.add_argument("--sqlite-path", required=True, help="SQLite 数据库路径")
    parser.add_argument("--export-json", default="", help="导出总 JSON 文件")
    parser.add_argument("--export-author-dir", default="", help="按作者拆分导出目录")
    parser.add_argument("--label", default="sqlite_snapshot", help="导出标签")
    return parser.parse_args()


def group_records_by_author(records: list[dict]) -> OrderedDict[str, list[dict]]:
    grouped: OrderedDict[str, list[dict]] = OrderedDict()
    for record in records:
        author = str(record.get("author", "")).strip() or "佚名"
        grouped.setdefault(author, []).append(record)
    return grouped


def write_json_atomic(path_str: str | Path, payload: dict) -> None:
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(f"{path.suffix}.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(path)


def export_snapshot(sqlite_path: str, export_json: str, export_author_dir: str, label: str) -> dict[str, int]:
    storage = SQLiteStorage(sqlite_path)
    try:
        records = storage.fetch_all_records()
    finally:
        storage.close()

    grouped = group_records_by_author(records)
    summary = {
        "records_total": len(records),
        "authors_total": len(grouped),
    }

    meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "label": label,
        "summary": summary,
        "grouped_counts_by_author": {author: len(items) for author, items in grouped.items()},
    }

    if export_json:
        write_json_atomic(
            export_json,
            {
                "meta": meta,
                "records": records,
            },
        )

    if export_author_dir:
        root = Path(export_author_dir)
        root.mkdir(parents=True, exist_ok=True)
        for author, items in grouped.items():
            write_json_atomic(
                root / f"{sanitize_filename(author)}.json",
                {
                    "meta": {
                        "generated_at": meta["generated_at"],
                        "label": label,
                        "author": author,
                        "records_total": len(items),
                    },
                    "records": items,
                },
            )
    return summary


def main() -> None:
    args = parse_args()
    summary = export_snapshot(
        sqlite_path=args.sqlite_path,
        export_json=args.export_json,
        export_author_dir=args.export_author_dir,
        label=args.label,
    )
    print(summary)


if __name__ == "__main__":
    main()
