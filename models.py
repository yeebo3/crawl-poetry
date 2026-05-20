from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class SitePayload:
    source_name: str
    title: str = ""
    author: str = ""
    dynasty: str = ""
    content: str = ""
    annotation: str = ""
    translation: str = ""
    analysis: str = ""
    source_url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PoemRecord:
    title: str = ""
    author: str = ""
    dynasty: str = ""
    content: str = ""
    annotation: str = ""
    translation: str = ""
    analysis: str = ""
    source: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "author": self.author,
            "dynasty": self.dynasty,
            "content": self.content,
            "annotation": self.annotation,
            "translation": self.translation,
            "analysis": self.analysis,
            "source": list(self.source),
        }


@dataclass(slots=True)
class Job:
    url: str
    site: str
    job_type: str
    status: str
    attempts: int
    meta: dict[str, Any]

