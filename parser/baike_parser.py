from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup, Tag

from errors import ParseError
from parser.html_utils import normalize_multiline_text, normalize_paragraphs, tag_text


POETRY_HINTS = ("诗作", "词作", "诗词", "古诗", "词牌")
NON_POETRY_HINTS = ("歌曲", "专辑", "电视剧", "电影", "动画", "游戏", "小说", "图书")
ANALYSIS_KEYWORDS = ("赏析", "鉴赏", "评析", "创作背景", "名家点评", "作品评价", "艺术特色")


@dataclass(slots=True)
class BaikeParsedPage:
    title: str
    author: str = ""
    dynasty: str = ""
    content: str = ""
    annotation: str = ""
    translation: str = ""
    analysis: str = ""
    summary: str = ""
    lemma_desc: str = ""
    description: str = ""
    sections: dict[str, str] = field(default_factory=dict)
    page_data: dict[str, Any] = field(default_factory=dict)


class BaikeParser:
    def parse_page_data(self, html: str) -> dict[str, Any]:
        match = re.search(r"window\.PAGE_DATA\s*=\s*(\{.*?\})</script>", html)
        if not match:
            raise ParseError("window.PAGE_DATA not found")
        return json.loads(match.group(1))

    def parse_page(self, html: str) -> BaikeParsedPage:
        page_data = self.parse_page_data(html)
        soup = BeautifulSoup(html, "html.parser")
        sections = self._extract_sections(soup)
        summary = self._extract_summary(soup)
        author = self._card_value(page_data, "author")
        dynasty = self._card_value(page_data, "era")
        if not dynasty:
            dynasty = self._guess_dynasty(page_data.get("lemmaDesc", ""))
        content = self._pick_content(sections)
        annotation = self._pick_annotation(sections)
        translation = self._pick_translation(sections)
        analysis = self._pick_analysis(sections, summary)
        return BaikeParsedPage(
            title=str(page_data.get("lemmaTitle", "")),
            author=author,
            dynasty=dynasty,
            content=content,
            annotation=annotation,
            translation=translation,
            analysis=analysis,
            summary=summary,
            lemma_desc=str(page_data.get("lemmaDesc", "")),
            description=str(page_data.get("description", "")),
            sections=sections,
            page_data=page_data,
        )

    def score_candidate(
        self,
        parsed: BaikeParsedPage,
        expected_title: str,
        expected_author: str = "",
        expected_dynasty: str = "",
    ) -> int:
        score = 0
        desc_text = " ".join(
            [
                parsed.lemma_desc,
                parsed.description,
                parsed.summary,
                parsed.analysis[:200],
            ]
        )
        if parsed.title == expected_title:
            score += 25
        elif expected_title and expected_title in parsed.title:
            score += 10
        if expected_author:
            if expected_author and expected_author in (parsed.author or ""):
                score += 40
            elif expected_author in desc_text:
                score += 20
            else:
                score -= 20
        if expected_dynasty:
            if expected_dynasty in (parsed.dynasty or ""):
                score += 12
            elif expected_dynasty in desc_text:
                score += 6
        if any(hint in desc_text for hint in POETRY_HINTS):
            score += 20
        if any(hint in desc_text for hint in NON_POETRY_HINTS):
            score -= 25
        if parsed.analysis:
            score += 6
        if parsed.annotation or parsed.translation:
            score += 6
        return score

    def _extract_summary(self, soup: BeautifulSoup) -> str:
        paragraphs = [tag_text(node) for node in soup.select(".J-summary [data-tag='paragraph']")]
        return normalize_paragraphs(paragraphs)

    def _extract_sections(self, soup: BeautifulSoup) -> dict[str, str]:
        root = soup.select_one("div.J-lemma-content")
        if root is None:
            return {}
        sections: OrderedDict[str, list[str]] = OrderedDict()
        current_title = ""
        for child in root.find_all(recursive=False):
            if not isinstance(child, Tag):
                continue
            if child.get("data-tag") == "header":
                current_title = child.get("data-name") or normalize_multiline_text(child.get_text(" ", strip=True))
                sections.setdefault(current_title, [])
                continue
            if not current_title:
                continue
            text = self._extract_section_body(child)
            if text:
                sections[current_title].append(text)
        return {title: normalize_paragraphs(parts) for title, parts in sections.items() if normalize_paragraphs(parts)}

    def _extract_section_body(self, node: Tag) -> str:
        clone = BeautifulSoup(str(node), "html.parser")
        for bad in clone.select("script, style, sup, svg"):
            bad.decompose()
        for bad in clone.select("[class*='ttsBtn'], [class*='viewTip'], [class*='moduleLink']"):
            bad.decompose()
        return tag_text(clone)

    def _card_value(self, page_data: dict[str, Any], key: str) -> str:
        card = page_data.get("card") or {}
        if not isinstance(card, dict):
            return ""
        left = card.get("left") or []
        right = card.get("right") or []
        for block in left + right:
            if not isinstance(block, dict):
                continue
            if block.get("key") != key:
                continue
            texts: list[str] = []
            for item in block.get("data") or []:
                if not isinstance(item, dict):
                    continue
                for piece in item.get("text") or []:
                    if not isinstance(piece, dict):
                        continue
                    text = str(piece.get("text", "")).strip()
                    if text:
                        texts.append(text)
            return normalize_multiline_text("".join(texts))
        return ""

    def _guess_dynasty(self, lemma_desc: str) -> str:
        for dynasty in ("先秦", "汉代", "魏晋", "南北朝", "隋代", "唐代", "宋代", "元代", "明代", "清代", "近代"):
            if dynasty in lemma_desc:
                return dynasty
        return ""

    def _pick_content(self, sections: dict[str, str]) -> str:
        for title in ("作品原文", "明代版本", "宋代版本", "原文"):
            if sections.get(title):
                return sections[title]
        return ""

    def _pick_annotation(self, sections: dict[str, str]) -> str:
        for title in ("词句注释", "注释"):
            if sections.get(title):
                return sections[title]
        if sections.get("注释译文") and "白话译文" not in sections:
            return sections["注释译文"]
        return ""

    def _pick_translation(self, sections: dict[str, str]) -> str:
        for title in ("白话译文", "现代译文", "译文"):
            if sections.get(title):
                return sections[title]
        return ""

    def _pick_analysis(self, sections: dict[str, str], summary: str) -> str:
        picked = []
        for title, text in sections.items():
            if any(keyword in title for keyword in ANALYSIS_KEYWORDS):
                picked.append(text)
        if not picked and summary:
            picked.append(summary)
        return normalize_paragraphs(picked)
