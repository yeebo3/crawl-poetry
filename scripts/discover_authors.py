from __future__ import annotations

import argparse
from pathlib import Path

from bs4 import BeautifulSoup

from config import CrawlConfig
from http_client import ResilientHttpClient
from parser.gushiwen_parser import GUSHIWEN_BASE_URL
from utils import absolute_url


DEFAULT_START_URL = f"{GUSHIWEN_BASE_URL}/authors/default.aspx?c=%E4%B8%8D%E9%99%90"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="抓取古诗文网作者列表")
    parser.add_argument("--start-url", default=DEFAULT_START_URL, help="作者列表起始页")
    parser.add_argument("--output", default="data/seeds/gushiwen_authors_all.txt", help="作者名输出文件")
    parser.add_argument("--max-pages", type=int, default=None, help="最多抓取多少个作者列表页")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--sleep-min", type=float, default=0.8)
    parser.add_argument("--sleep-max", type=float, default=1.8)
    return parser.parse_args()


def extract_authors_and_next(html: str, current_url: str) -> tuple[list[str], str | None]:
    soup = BeautifulSoup(html, "html.parser")
    authors: list[str] = []
    seen: set[str] = set()
    for anchor in soup.select("a[href^='/authorv_'][href$='.aspx']"):
        name = anchor.get_text(" ", strip=True)
        if not name or name in seen:
            continue
        seen.add(name)
        authors.append(name)

    next_url = None
    for anchor in soup.select("a[href]"):
        if "下一页" not in anchor.get_text(" ", strip=True):
            continue
        next_url = absolute_url(current_url, anchor.get("href"))
        break
    return authors, next_url


def discover_all_authors(
    *,
    start_url: str,
    output_path: str,
    max_pages: int | None,
    config: CrawlConfig,
) -> tuple[int, int]:
    client = ResilientHttpClient(config)
    current_url = start_url
    visited_pages: set[str] = set()
    authors: list[str] = []
    seen_authors: set[str] = set()
    pages = 0

    while current_url and current_url not in visited_pages:
        if max_pages is not None and pages >= max_pages:
            break
        visited_pages.add(current_url)
        html = client.get_text(current_url, referer=GUSHIWEN_BASE_URL)
        page_authors, next_url = extract_authors_and_next(html, current_url)
        for author in page_authors:
            if author in seen_authors:
                continue
            seen_authors.add(author)
            authors.append(author)
        current_url = next_url
        pages += 1

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(authors) + ("\n" if authors else ""), encoding="utf-8")
    return len(authors), pages


def main() -> None:
    args = parse_args()
    config = CrawlConfig(
        timeout=args.timeout,
        retries=args.retries,
        sleep_min=args.sleep_min,
        sleep_max=args.sleep_max,
    )
    author_count, page_count = discover_all_authors(
        start_url=args.start_url,
        output_path=args.output,
        max_pages=args.max_pages,
        config=config,
    )
    print(
        {
            "output": args.output,
            "authors": author_count,
            "pages": page_count,
        }
    )


if __name__ == "__main__":
    main()
