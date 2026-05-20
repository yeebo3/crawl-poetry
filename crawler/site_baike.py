from __future__ import annotations

import logging
from urllib.parse import quote

from config import CrawlConfig
from errors import CrawlError
from http_client import ResilientHttpClient
from models import SitePayload
from parser.baike_parser import BaikeParser


logger = logging.getLogger(__name__)


BAIKE_BASE_URL = "https://baike.baidu.com"


class BaikeCrawler:
    def __init__(self, config: CrawlConfig) -> None:
        self.client = ResilientHttpClient(config)
        self.parser = BaikeParser()

    def fetch_poem(self, title: str, author: str = "", dynasty: str = "") -> SitePayload | None:
        best_score = -10_000
        best_parsed = None
        best_url = ""
        for candidate_url in self._candidate_urls(title, author):
            try:
                html = self.client.get_text(candidate_url, referer=BAIKE_BASE_URL)
                parsed = self.parser.parse_page(html)
                score = self.parser.score_candidate(parsed, title, author, dynasty)
                logger.info(
                    "Baike candidate url=%s title=%s desc=%s score=%s",
                    candidate_url,
                    parsed.title,
                    parsed.lemma_desc,
                    score,
                )
                if score > best_score:
                    best_score = score
                    best_parsed = parsed
                    best_url = candidate_url
            except CrawlError as exc:
                logger.warning("Skip invalid Baike candidate url=%s error=%s", candidate_url, exc)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Skip invalid Baike candidate url=%s error=%s", candidate_url, exc)

        if best_parsed is None or best_score < 25:
            logger.warning("No usable Baike candidate for title=%s author=%s", title, author)
            return None

        return SitePayload(
            source_name="baike",
            title=best_parsed.title,
            author=best_parsed.author,
            dynasty=best_parsed.dynasty,
            content=best_parsed.content,
            annotation=best_parsed.annotation,
            translation=best_parsed.translation,
            analysis=best_parsed.analysis,
            source_url=best_url,
            metadata={
                "lemma_desc": best_parsed.lemma_desc,
                "summary": best_parsed.summary,
                "sections": best_parsed.sections,
                "score": best_score,
            },
        )

    def _candidate_urls(self, title: str, author: str) -> list[str]:
        urls = [f"{BAIKE_BASE_URL}/item/{quote(title)}"]
        if author:
            urls.append(f"{BAIKE_BASE_URL}/search/word?word={quote(f'{title} {author}')}")
        return urls
