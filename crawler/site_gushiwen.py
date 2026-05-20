from __future__ import annotations

import logging
from collections import OrderedDict
from urllib.parse import urlencode

from config import CrawlConfig
from http_client import ResilientHttpClient
from models import SitePayload
from parser.gushiwen_parser import AjaxPanel, GUSHIWEN_BASE_URL, GushiwenParser


logger = logging.getLogger(__name__)


class GushiwenCrawler:
    def __init__(self, config: CrawlConfig) -> None:
        self.client = ResilientHttpClient(config)
        self.parser = GushiwenParser()

    def build_list_urls(
        self,
        *,
        dynasty: str = "",
        author: str = "",
        tag: str = "",
        pages: int = 1,
    ) -> list[str]:
        if pages <= 0:
            pages = 1
        urls = []
        for page in range(1, max(pages, 1) + 1):
            query = {
                "tstr": tag,
                "astr": author,
                "cstr": dynasty,
                "xstr": "",
            }
            if page > 1:
                query["page"] = str(page)
            urls.append(f"{GUSHIWEN_BASE_URL}/shiwens/default.aspx?{urlencode(query)}")
        return urls

    def discover_poem_urls(self, list_url: str) -> tuple[list[str], str | None]:
        html = self.client.get_text(list_url, referer=GUSHIWEN_BASE_URL)
        return self.parser.parse_list_page(html)

    def crawl_poem(self, poem_url: str) -> SitePayload:
        html = self.client.get_text(poem_url, referer=GUSHIWEN_BASE_URL)
        parsed = self.parser.parse_poem_page(html, poem_url)
        translation = parsed.inline_translation
        annotation = parsed.inline_annotation
        analysis_sections: OrderedDict[str, str] = OrderedDict(parsed.inline_analysis_sections.items())

        if parsed.fanyi_panels:
            for panel in parsed.fanyi_panels:
                ajax_translation, ajax_annotation = self._fetch_fanyi(panel, poem_url)
                if len(ajax_translation) > len(translation):
                    translation = ajax_translation
                if len(ajax_annotation) > len(annotation):
                    annotation = ajax_annotation

        if parsed.shangxi_panels:
            for panel in parsed.shangxi_panels:
                title, text = self._fetch_shangxi(panel, poem_url)
                if title and text and len(text) > len(analysis_sections.get(title, "")):
                    analysis_sections[title] = text

        if parsed.detail_idjm and (
            len(annotation) < 30 or len(translation) < 20 or not analysis_sections
        ):
            overlay = self._fetch_detail_overlay(parsed.detail_idjm, poem_url)
            if len(overlay["translation"]) > len(translation):
                translation = overlay["translation"]
            if len(overlay["annotation"]) > len(annotation):
                annotation = overlay["annotation"]
            if overlay["analysis"] and len(overlay["analysis"]) > len(analysis_sections.get("综合解析", "")):
                analysis_sections["综合解析"] = overlay["analysis"]

        analysis = self._compose_analysis(analysis_sections)
        logger.info(
            "Gushiwen parsed title=%s author=%s annotation_len=%s analysis_len=%s",
            parsed.title,
            parsed.author,
            len(annotation),
            len(analysis),
        )
        return SitePayload(
            source_name="gushiwen",
            title=parsed.title,
            author=parsed.author,
            dynasty=parsed.dynasty,
            content=parsed.content,
            annotation=annotation,
            translation=translation,
            analysis=analysis,
            source_url=poem_url,
            metadata={"analysis_sections": dict(analysis_sections)},
        )

    def _fetch_fanyi(self, panel: AjaxPanel, referer: str) -> tuple[str, str]:
        url = (
            f"{GUSHIWEN_BASE_URL}/nocdn/ajaxfanyi.aspx"
            f"?id={panel.panel_id}&idjm={panel.idjm}&idStr={panel.id_str}"
        )
        html = self.client.get_text(url, referer=referer)
        return self.parser.parse_fanyi_block(html)

    def _fetch_shangxi(self, panel: AjaxPanel, referer: str) -> tuple[str, str]:
        url = (
            f"{GUSHIWEN_BASE_URL}/nocdn/ajaxshangxi.aspx"
            f"?id={panel.panel_id}&idjm={panel.idjm}&idStr={panel.id_str}"
        )
        html = self.client.get_text(url, referer=referer)
        return self.parser.parse_analysis_block(html)

    def _fetch_detail_overlay(self, detail_idjm: str, referer: str) -> dict[str, str]:
        url = (
            f"{GUSHIWEN_BASE_URL}/nocdn/ajaxshiwenDetailCont.aspx"
            f"?id={detail_idjm}&value=yizhushang"
        )
        html = self.client.get_text(url, referer=referer)
        return self.parser.parse_detail_overlay(html)

    def _compose_analysis(self, sections: OrderedDict[str, str] | dict[str, str]) -> str:
        priority = ["创作背景", "赏析", "评析", "简析", "鉴赏", "名家点评", "版本说明", "综合解析"]
        ordered = []
        seen = set()
        for title in priority:
            if title in sections and sections[title]:
                ordered.append(sections[title])
                seen.add(title)
        for title, text in sections.items():
            if title not in seen and text:
                ordered.append(text)
        return "\n\n".join(text.strip() for text in ordered if text.strip()).strip()
