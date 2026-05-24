"""Layer 3: Style Router - 风格路由。

BookAnalysis → SkillName

规则(见 systemPatterns.md):
    fiction      → storyteller
    business     → analyst
    science      → analyst
    practical    → teacher
    tech         → teacher
    philosophy   → philosopher
    history      → narrator
    biography    → narrator
    general      → analyst (default)

低置信度(< CONFIDENCE_THRESHOLD)走 DEFAULT_SKILL。

不调 LLM,纯字典查找。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, BookType, SkillName

DEFAULT_SKILL: SkillName = "analyst"
CONFIDENCE_THRESHOLD: float = 0.6

_BOOK_TYPE_TO_SKILL: dict[BookType, SkillName] = {
    "fiction": "storyteller",
    "business": "analyst",
    "science": "analyst",
    "practical": "teacher",
    "tech": "teacher",
    "philosophy": "philosopher",
    "history": "narrator",
    "biography": "narrator",
    "general": "analyst",
}


def route(
    analysis: BookAnalysis,
    *,
    default_skill: SkillName = DEFAULT_SKILL,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
) -> SkillName:
    """根据 BookAnalysis 选 SKILL 名。

    - confidence < threshold → default_skill
    - book_type 未知 → default_skill
    """
    if analysis.confidence < confidence_threshold:
        return default_skill
    return _BOOK_TYPE_TO_SKILL.get(analysis.book_type, default_skill)
