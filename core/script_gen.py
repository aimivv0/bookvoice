"""Layer 4: Script Generator - 脚本生成。

(BookAnalysis, SkillName) → Script

按 SkillName 加载对应 prompt(prompts/<skill>.txt)调 LLM 生成脚本。
含情感标注 / 停顿标注。

完整实现见 P1-6 (与 Style Router 同 task)。
"""
from __future__ import annotations

from core.schemas import BookAnalysis, Script, SkillName


def generate(analysis: BookAnalysis, skill: SkillName, duration_min: int) -> Script:
    """按指定 SKILL 生成 Script。

    Raises:
        NotImplementedError: P1-6 尚未实现
    """
    raise NotImplementedError("Layer 4 Script Generator 将在 P1-6 实现")
