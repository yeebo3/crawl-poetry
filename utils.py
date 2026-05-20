from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin


def ensure_parent(path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def absolute_url(base_url: str, path: str | None) -> str:
    if not path:
        return ""
    return urljoin(base_url, path)


def stable_record_id(title: str, author: str, dynasty: str) -> str:
    base = "||".join(part.strip() for part in (title, author, dynasty))
    return hashlib.md5(base.encode("utf-8")).hexdigest()


def dumps_json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def sanitize_filename(value: str, fallback: str = "unknown") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", value.strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    return cleaned or fallback
