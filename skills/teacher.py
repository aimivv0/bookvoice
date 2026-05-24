"""SKILL: Teacher (老师)

适用 book_type: practical / tech
解读结构: 学习目标 → 概念 → 步骤 → 误区 → 例子 → 进阶 → 路径
Prompt: prompts/teacher.txt (P1-2)

完整实现见 P1-6。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script

SKILL_NAME = "teacher"


def generate(analysis: BookAnalysis, duration_min: int) -> Script:
    """以 Teacher 风格生成 Script。"""
    raise NotImplementedError(f"SKILL '{SKILL_NAME}' 将在 P1-6 实现")
