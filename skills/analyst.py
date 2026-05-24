"""SKILL: Analyst (分析师)

适用 book_type: business / science
解读结构: 问题 → 论点 → 框架 → 案例 → 对比 → 行动建议 → 总结
Prompt: prompts/analyst.txt (P1-2)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script

SKILL_NAME = "analyst"


def generate(analysis: BookAnalysis, duration_min: int) -> Script:
    """以 Analyst 风格生成 Script。"""
    raise NotImplementedError(f"SKILL '{SKILL_NAME}' 将在 P1-6 实现")
