"""SKILL: Storyteller (故事家)

适用 book_type: fiction
解读结构: 钩子 → 背景 → 情节 → 人物 → 主题 → 金句 → 收获
Prompt: prompts/storyteller.txt

按 AGENTS.md 5.2,本模块只暴露元数据常量,解读逻辑全部在 prompt 模板里,
调度逻辑在 core/script_gen.py。
"""
from __future__ import annotations

SKILL_NAME = "storyteller"
PROMPT_FILE = "storyteller.txt"
SECTION_TITLES = ("钩子", "背景", "情节", "人物", "主题", "金句", "收获")
