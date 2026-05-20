from __future__ import annotations

import re
from collections import OrderedDict

from bs4 import BeautifulSoup, NavigableString, Tag


MULTISPACE_RE = re.compile(r"[ \t\r\f\v]+")
MULTIBLANK_RE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    text = MULTISPACE_RE.sub(" ", text)
    text = text.replace(" \n", "\n").replace("\n ", "\n")
    return text.strip()


def normalize_multiline_text(text: str) -> str:
    lines = [clean_text(line) for line in text.splitlines()]
    kept = [line for line in lines if line]
    return MULTIBLANK_RE.sub("\n\n", "\n".join(kept)).strip()


def normalize_paragraphs(texts: list[str]) -> str:
    unique = OrderedDict()
    for text in texts:
        cleaned = normalize_multiline_text(text)
        if cleaned:
            unique[cleaned] = None
    return "\n\n".join(unique.keys()).strip()


def html_fragment_to_text(fragment: str | Tag | BeautifulSoup, *, separator: str = "\n") -> str:
    if isinstance(fragment, (Tag, BeautifulSoup)):
        node = fragment
    else:
        node = BeautifulSoup(fragment, "html.parser")
    for bad in node.select("script, style, sup"):
        bad.decompose()
    return normalize_multiline_text(node.get_text(separator, strip=True))


def tag_text(tag: Tag | None, *, separator: str = "\n") -> str:
    if tag is None:
        return ""
    return html_fragment_to_text(tag, separator=separator)


def remove_trailing_reference_lines(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line.startswith("参考资料"):
            break
        lines.append(line)
    return normalize_multiline_text("\n".join(lines))


def text_without_links(tag: Tag) -> str:
    clone = BeautifulSoup(str(tag), "html.parser")
    for a in clone.select("a[title='收起'], a[href^='javascript:']"):
        a.decompose()
    return tag_text(clone)


def direct_child_tags(tag: Tag) -> list[Tag]:
    return [child for child in tag.children if isinstance(child, Tag)]


def direct_text_content(tag: Tag) -> str:
    parts: list[str] = []
    for child in tag.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag) and child.name == "br":
            parts.append("\n")
        elif isinstance(child, Tag):
            parts.append(child.get_text("\n", strip=True))
    return normalize_multiline_text("".join(parts))

