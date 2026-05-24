"""SKILL: Narrator (叙述者)

适用 book_type: history / biography
解读结构: 时代 → 人物 → 转折 → 背景 → 评价 → 启示 → 遗产
Prompt: prompts/narrator.txt
"""
from __future__ import annotations

SKILL_NAME = "narrator"
PROMPT_FILE = "narrator.txt"
SECTION_TITLES = ("时代", "人物", "转折", "背景", "评价", "启示", "遗产")
