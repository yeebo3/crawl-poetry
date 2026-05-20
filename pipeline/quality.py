from __future__ import annotations


ANALYSIS_KEYWORDS = ("意象", "情感", "手法", "表达", "诗人", "意境", "背景", "赏析", "鉴赏")
ANNOTATION_KEYWORDS = ("注释", "解释", "指", "意思", "通假", "比喻", "古义")
BAD_HINTS = ("歌曲", "电影", "电视剧", "专辑", "游戏", "动画")


def score_field(text: str, field_name: str) -> float:
    text = (text or "").strip()
    if not text:
        return 0.0
    length = len(text)
    length_score = min(length / 280.0, 1.0)
    keyword_score = 0.0
    if field_name == "analysis":
        keyword_score = min(sum(keyword in text for keyword in ANALYSIS_KEYWORDS) / 4.0, 1.0)
    elif field_name == "annotation":
        keyword_score = min(sum(keyword in text for keyword in ANNOTATION_KEYWORDS) / 3.0, 1.0)
    penalty = 0.0
    if any(hint in text for hint in BAD_HINTS):
        penalty = 0.6
    return max(0.0, min(1.0, 0.65 * length_score + 0.35 * keyword_score - penalty))


def is_field_usable(text: str, field_name: str, threshold: float = 0.18) -> bool:
    return score_field(text, field_name) >= threshold

