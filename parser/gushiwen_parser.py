from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

from errors import ParseError
from parser.html_utils import (
    clean_text,
    direct_child_tags,
    normalize_multiline_text,
    normalize_paragraphs,
    tag_text,
    text_without_links,
)
from utils import absolute_url


GUSHIWEN_BASE_URL = "https://www.gushiwen.cn"
ANALYSIS_TITLES = ("赏析", "鉴赏", "评析", "简析", "创作背景", "背景", "点评", "版本说明")


@dataclass(slots=True)
class AjaxPanel:
    panel_id: str
    idjm: str
    id_str: str


@dataclass(slots=True)
class GushiwenPage:
    url: str
    slug: str
    title: str
    author: str
    dynasty: str
    content: str
    inline_translation: str = ""
    inline_annotation: str = ""
    inline_analysis_sections: dict[str, str] = field(default_factory=dict)
    fanyi_panels: list[AjaxPanel] = field(default_factory=list)
    shangxi_panels: list[AjaxPanel] = field(default_factory=list)
    detail_idjm: str = ""


class GushiwenParser:
    def parse_list_page(self, html: str) -> tuple[list[str], str | None]:
        soup = BeautifulSoup(html, "html.parser")
        urls: OrderedDict[str, None] = OrderedDict()
        for link in soup.select("div.left div.sons p > a[href^='/shiwenv_'][href$='.aspx']"):
            href = link.get("href")
            if href:
                urls[absolute_url(GUSHIWEN_BASE_URL, href)] = None
        next_link = soup.find("a", class_="amore", string=lambda value: value and "下一页" in value)
        next_url = absolute_url(GUSHIWEN_BASE_URL, next_link.get("href")) if next_link else None
        return list(urls.keys()), next_url

    def parse_poem_page(self, html: str, url: str) -> GushiwenPage:
        soup = BeautifulSoup(html, "html.parser")
        slug = self._extract_slug(url, html)
        title_node = soup.select_one("#sonsyuanwen h1")
        content_node = soup.select_one("#sonsyuanwen div.contson")
        if title_node is None or content_node is None:
            raise ParseError(f"failed to parse main poem block: {url}")

        source_links = soup.select("#sonsyuanwen p.source a")
        author = clean_text(source_links[0].get_text()) if source_links else ""
        dynasty = ""
        if len(source_links) > 1:
            dynasty = clean_text(source_links[1].get_text().strip("〔〕"))

        inline_translation = ""
        inline_annotation = ""
        inline_analysis: OrderedDict[str, str] = OrderedDict()
        for container in soup.select("div.left > div"):
            body = container.select_one("div.contyishang")
            header = container.select_one("div.contyishang h2 span")
            if body is None or header is None:
                continue
            section_title = clean_text(header.get_text())
            if "译文" in section_title or "注释" in section_title:
                translation, annotation = self.parse_fanyi_block(str(container))
                if len(translation) > len(inline_translation):
                    inline_translation = translation
                if len(annotation) > len(inline_annotation):
                    inline_annotation = annotation
            elif any(keyword in section_title for keyword in ANALYSIS_TITLES):
                section_text = self.parse_analysis_block(str(container))[1]
                if section_text:
                    inline_analysis[section_title] = section_text

        return GushiwenPage(
            url=url,
            slug=slug,
            title=clean_text(title_node.get_text()),
            author=author,
            dynasty=dynasty,
            content=tag_text(content_node),
            inline_translation=inline_translation,
            inline_annotation=inline_annotation,
            inline_analysis_sections=dict(inline_analysis),
            fanyi_panels=self._extract_panels(html, slug, "fanyiShow"),
            shangxi_panels=self._extract_panels(html, slug, "shangxiShow"),
            detail_idjm=self._extract_detail_idjm(html, slug),
        )

    def parse_fanyi_block(self, html: str) -> tuple[str, str]:
        soup = BeautifulSoup(html, "html.parser")
        container = soup.select_one("div.contyishang") or soup
        paragraph_nodes = container.find_all("p", recursive=False)
        if not paragraph_nodes:
            paragraph_nodes = container.find_all("p")
        paragraphs = [
            normalize_multiline_text(text_without_links(p))
            for p in paragraph_nodes
        ]
        if not paragraphs:
            paragraphs = [normalize_multiline_text(text_without_links(container))]
        translation_parts: list[str] = []
        annotation_parts: list[str] = []
        for paragraph in paragraphs:
            if not paragraph:
                continue
            stripped = paragraph.replace("▲", "").strip()
            if stripped.startswith("译文"):
                translation_parts.append(self._strip_heading(stripped, "译文"))
                continue
            if stripped.startswith("注释"):
                annotation_parts.append(self._strip_heading(stripped, "注释"))
                continue
            if "\n注释\n" in stripped:
                left, _, right = stripped.partition("\n注释\n")
                translation_parts.append(self._strip_heading(left, "译文"))
                annotation_parts.append(clean_text(right))
                continue
            if translation_parts:
                annotation_parts.append(stripped)
            else:
                translation_parts.append(stripped)
        return normalize_paragraphs(translation_parts), normalize_paragraphs(annotation_parts)

    def parse_analysis_block(self, html: str) -> tuple[str, str]:
        soup = BeautifulSoup(html, "html.parser")
        title = clean_text(tag_text(soup.select_one("h2 span"), separator=" "))
        body = soup.select_one("div.contyishang") or soup
        paragraphs = []
        paragraph_nodes = body.find_all("p", recursive=False)
        if not paragraph_nodes:
            paragraph_nodes = body.find_all("p")
        for paragraph in paragraph_nodes:
            text = normalize_multiline_text(text_without_links(paragraph)).replace("▲", "").strip()
            if text:
                paragraphs.append(text)
        if not paragraphs:
            raw_text = normalize_multiline_text(text_without_links(body)).replace("▲", "").strip()
            if raw_text:
                paragraphs.append(raw_text)
        return title, normalize_paragraphs(paragraphs)

    def parse_detail_overlay(self, html: str) -> dict[str, str]:
        soup = BeautifulSoup(html, "html.parser")
        content_box = soup.select_one("div.contson")
        if content_box is None:
            return {"translation": "", "annotation": "", "analysis": ""}

        translation_parts = []
        annotation_parts = []
        for span in content_box.find_all("span"):
            style = span.get("style", "")
            text = clean_text(span.get_text())
            if not text:
                continue
            if "518564" in style:
                translation_parts.append(text)
            elif "af9100" in style:
                annotation_parts.append(text)

        analysis_parts = []
        after_hr = False
        for child in direct_child_tags(content_box):
            if child.name == "div" and "hr" in child.get("class", []):
                after_hr = True
                continue
            if after_hr and child.name == "p":
                text = tag_text(child)
                if text:
                    analysis_parts.append(text)
        return {
            "translation": normalize_paragraphs(translation_parts),
            "annotation": normalize_paragraphs(annotation_parts),
            "analysis": normalize_paragraphs(analysis_parts),
        }

    def _extract_slug(self, url: str, html: str) -> str:
        patterns = [
            re.compile(r"/shiwenv_([0-9a-z]+)\.aspx"),
            re.compile(r"[?&]id=([0-9a-z]+)"),
            re.compile(r'id="zhengwen([0-9a-z]+)"'),
        ]
        for pattern in patterns:
            match = pattern.search(url) or pattern.search(html)
            if match:
                return match.group(1)
        raise ParseError(f"failed to extract poem slug: {url}")

    def _extract_detail_idjm(self, html: str, slug: str) -> str:
        pattern = re.compile(r"On(?:Zhushi|Yiwen|Shangxi)(?:Detail|230427|260129)?\('([^']+)','([^']+)'\)")
        for match in pattern.finditer(html):
            if match.group(1) == slug:
                return match.group(2)
        return ""

    def _extract_panels(self, html: str, slug: str, function_name: str) -> list[AjaxPanel]:
        pattern = re.compile(rf"{function_name}\((\d+),\s*'([^']+)'(?:,\s*'([^']+)')?\)")
        panels: OrderedDict[str, AjaxPanel] = OrderedDict()
        for match in pattern.finditer(html):
            panel_id, idjm, id_str = match.groups()
            key = f"{panel_id}:{idjm}"
            if key not in panels:
                panels[key] = AjaxPanel(panel_id=panel_id, idjm=idjm, id_str=id_str or slug)
        return list(panels.values())

    def _strip_heading(self, text: str, heading: str) -> str:
        text = text.strip()
        if text.startswith(heading):
            text = text[len(heading) :]
        first_line, _, remainder = text.partition("\n")
        if clean_text(first_line) == heading:
            text = remainder
        return clean_text(text.lstrip("：: "))
