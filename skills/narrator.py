"""SKILL: Narrator (叙述者)

适用 book_type: history / biography
解读结构: 时代 → 人物 → 转折 → 背景 → 评价 → 启示 → 遗产
Prompt: prompts/narrator.txt (P1-2)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script

SKILL_NAME = "narrator"


def generate(analysis: BookAnalysis, duration_min: int) -> Script:
    """以 Narrator 风格生成 Script。"""
    raise NotImplementedError(f"SKILL '{SKILL_NAME}' 将在 P1-6 实现")
