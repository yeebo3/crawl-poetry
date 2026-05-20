from __future__ import annotations

from models import PoemRecord
from parser.html_utils import normalize_multiline_text, normalize_paragraphs
from pipeline.quality import is_field_usable
from pipeline.script_converter import ScriptConverter


class DataCleaner:
    def __init__(self) -> None:
        self.converter = ScriptConverter()

    def clean_record(self, record: PoemRecord) -> PoemRecord:
        return PoemRecord(
            title=self._clean_inline(record.title),
            author=self._clean_inline(record.author),
            dynasty=self._clean_inline(record.dynasty.strip("〔〕")),
            content=self._clean_content(record.content),
            annotation=self._clean_long_text(record.annotation),
            translation=self._clean_long_text(record.translation),
            analysis=self._clean_long_text(record.analysis),
            source=sorted(dict.fromkeys(record.source)),
        )

    def is_usable(self, record: PoemRecord) -> bool:
        if not record.title or not record.content:
            return False
        return bool(record.translation or record.annotation or record.analysis)

    def _clean_inline(self, text: str) -> str:
        return normalize_multiline_text(self.converter.convert(text)).replace("\n", " ")

    def _clean_content(self, text: str) -> str:
        text = self.converter.convert(text).replace("▲", "")
        return normalize_multiline_text(text)

    def _clean_long_text(self, text: str) -> str:
        text = self.converter.convert(text)
        for fragment in ("▲", "展开阅读全文", "收起", "参考资料："):
            text = text.replace(fragment, "")
        paragraphs = []
        for piece in text.split("\n\n"):
            cleaned = normalize_multiline_text(piece)
            if cleaned:
                paragraphs.append(cleaned)
        cleaned_text = normalize_paragraphs(paragraphs)
        return cleaned_text

    def keep_analysis(self, text: str) -> bool:
        return is_field_usable(text, "analysis")
