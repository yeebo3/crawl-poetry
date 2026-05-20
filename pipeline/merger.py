from __future__ import annotations

from models import PoemRecord, SitePayload
from parser.html_utils import normalize_multiline_text, normalize_paragraphs
from pipeline.quality import score_field


class MultiSourceMerger:
    def needs_supplement(self, payload: SitePayload) -> bool:
        annotation_score = score_field(payload.annotation, "annotation")
        analysis_score = score_field(payload.analysis, "analysis")
        return annotation_score < 0.3 or analysis_score < 0.35

    def merge(self, primary: SitePayload, supplement: SitePayload | None = None) -> PoemRecord:
        if supplement is None:
            return PoemRecord(
                title=primary.title,
                author=primary.author,
                dynasty=primary.dynasty,
                content=primary.content,
                annotation=primary.annotation,
                translation=primary.translation,
                analysis=primary.analysis,
                source=[primary.source_name],
            )

        merged_annotation = self._merge_field(primary.annotation, supplement.annotation, "annotation")
        merged_translation = self._merge_field(primary.translation, supplement.translation, "translation")
        merged_analysis = self._merge_analysis(primary.analysis, supplement.analysis)
        return PoemRecord(
            title=primary.title or supplement.title,
            author=primary.author or supplement.author,
            dynasty=primary.dynasty or supplement.dynasty,
            content=primary.content or supplement.content,
            annotation=merged_annotation,
            translation=merged_translation,
            analysis=merged_analysis,
            source=sorted(dict.fromkeys([primary.source_name, supplement.source_name])),
        )

    def _merge_field(self, primary_text: str, supplement_text: str, field_name: str) -> str:
        primary_text = normalize_multiline_text(primary_text)
        supplement_text = normalize_multiline_text(supplement_text)
        if not primary_text:
            return supplement_text
        if not supplement_text:
            return primary_text
        primary_score = score_field(primary_text, field_name)
        supplement_score = score_field(supplement_text, field_name)
        if supplement_score > primary_score + 0.1:
            return supplement_text
        return primary_text

    def _merge_analysis(self, primary_text: str, supplement_text: str) -> str:
        primary_text = normalize_multiline_text(primary_text)
        supplement_text = normalize_multiline_text(supplement_text)
        if not primary_text:
            return supplement_text
        if not supplement_text:
            return primary_text
        primary_score = score_field(primary_text, "analysis")
        supplement_score = score_field(supplement_text, "analysis")
        if supplement_score > primary_score + 0.15:
            return normalize_paragraphs([supplement_text, primary_text])
        if len(primary_text) < 240 and len(supplement_text) > len(primary_text):
            return normalize_paragraphs([primary_text, supplement_text])
        return primary_text

