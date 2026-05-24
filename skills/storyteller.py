"""SKILL: Storyteller (故事家)

适用 book_type: fiction
解读结构: 钩子 → 背景 → 情节 → 人物 → 主题 → 金句 → 收获
Prompt: prompts/storyteller.txt (P1-2)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script

SKILL_NAME = "storyteller"


def generate(analysis: BookAnalysis, duration_min: int) -> Script:
    """以 Storyteller 风格生成 Script。"""
    raise NotImplementedError(f"SKILL '{SKILL_NAME}' 将在 P1-6 实现")
