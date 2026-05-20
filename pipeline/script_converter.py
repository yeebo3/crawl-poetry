from __future__ import annotations


class ScriptConverter:
    """Reserved interface for future simplified/traditional conversion."""

    def convert(self, text: str, target: str = "simplified") -> str:
        _ = target
        return text

