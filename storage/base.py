from __future__ import annotations

from abc import ABC, abstractmethod

from models import PoemRecord


class BaseStorage(ABC):
    @abstractmethod
    def upsert(self, record: PoemRecord) -> None:
        raise NotImplementedError

    @abstractmethod
    def fetch_all_records(self) -> list[dict]:
        raise NotImplementedError

    @abstractmethod
    def export_jsonl(self, output_path: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError
