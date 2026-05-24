"""Layer 3: Style Router - 风格路由。

BookAnalysis → SkillName (字符串)

根据 book_type 选择对应 SKILL。简单字典 + 阈值规则,**不调 LLM**。

映射(见 systemPatterns.md):
    fiction      → storyteller
    business     → analyst
    science      → analyst (突出论点框架)
    practical    → teacher
    tech         → teacher
    philosophy   → philosopher
    history      → narrator
    biography    → narrator
    general      → analyst (兜底)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, SkillName


def route(analysis: BookAnalysis) -> SkillName:
    """根据 BookAnalysis 选 SKILL 名。

    Raises:
        NotImplementedError: P1-6 尚未实现
    """
    raise NotImplementedError("Layer 3 Style Router 将在 P1-6 实现")
