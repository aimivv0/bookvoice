"""SKILL: Philosopher (哲学家)

适用 book_type: philosophy
解读结构: 问题 → 背景 → 观点 → 对比 → 反思 → 应用 → 开放
Prompt: prompts/philosopher.txt (P1-2)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script

SKILL_NAME = "philosopher"


def generate(analysis: BookAnalysis, duration_min: int) -> Script:
    """以 Philosopher 风格生成 Script。"""
    raise NotImplementedError(f"SKILL '{SKILL_NAME}' 将在 P1-6 实现")
