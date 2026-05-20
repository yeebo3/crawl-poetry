from __future__ import annotations

import logging
import random
import threading
import time

import requests

from config import CrawlConfig
from errors import FetchError


logger = logging.getLogger(__name__)


class ResilientHttpClient:
    def __init__(self, config: CrawlConfig) -> None:
        self.config = config
        self._local = threading.local()

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update(
                {
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Pragma": "no-cache",
                    "Upgrade-Insecure-Requests": "1",
                }
            )
            self._local.session = session
        return session

    def get_text(self, url: str, *, referer: str | None = None) -> str:
        session = self._session()
        last_error: Exception | None = None
        for attempt in range(1, self.config.retries + 1):
            headers = {"User-Agent": random.choice(self.config.user_agents)}
            if referer:
                headers["Referer"] = referer
            time.sleep(random.uniform(self.config.sleep_min, self.config.sleep_max))
            try:
                response = session.get(url, headers=headers, timeout=self.config.timeout)
                response.raise_for_status()
                if not response.encoding:
                    response.encoding = response.apparent_encoding or "utf-8"
                text = response.text
                if not text.strip():
                    raise FetchError(f"empty response: {url}")
                logger.debug("Fetched %s with status=%s", url, response.status_code)
                return text
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning(
                    "Fetch failed url=%s attempt=%s/%s error=%s",
                    url,
                    attempt,
                    self.config.retries,
                    exc,
                )
                if attempt < self.config.retries:
                    time.sleep(self.config.retry_backoff * attempt)
        raise FetchError(f"failed to fetch {url}: {last_error}") from last_error

