"""Layer 4: Script Generator - 脚本生成。

(BookAnalysis, BookMetadata, SkillName, duration_min) → Script

工作流:
  1. 按 skill_name 找对应 skills 模块,取 PROMPT_FILE
  2. 加载 prompts/<file>,用 BookAnalysis + metadata 字段填占位符
  3. 调 LLM,解析 JSON 构造 Script
  4. 估算每段时长(中文 280 字/分钟,见 config.yaml)

skills/*.py 只暴露 SKILL_NAME / PROMPT_FILE / SECTION_TITLES 常量,
解读规则全部在 prompts/<skill>.txt(AGENTS.md 5.2)。
"""
from __future__ import annotations

import importlib
import json
import re
from pathlib import Path
from typing import get_args

from core.llm import LLM
from core.schemas import (
    BookAnalysis,
    BookMetadata,
    Emotion,
    LLMMessage,
    Script,
    ScriptSection,
    SkillName,
)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
CHINESE_WORDS_PER_MINUTE = 280  # 与 config.yaml: script_generator.chinese_words_per_minute 对齐
VALID_SKILLS: tuple[str, ...] = get_args(SkillName)
VALID_EMOTIONS: tuple[str, ...] = get_args(Emotion)


class ScriptGenError(Exception):
    """Script Generator 异常基类。"""


def generate(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    skill: SkillName,
    duration_min: int,
    *,
    llm: LLM | None = None,
) -> Script:
    """按指定 SKILL 生成 Script。

    Args:
        analysis: Analyzer 输出
        metadata: Parser 输出的元数据(取 title/author)
        skill: route() 选出的 SKILL 名
        duration_min: 目标时长(分钟)
        llm: 可选注入(测试用)
    """
    if skill not in VALID_SKILLS:
        raise ScriptGenError(
            f"未知 SKILL: {skill!r},合法值: {VALID_SKILLS}"
        )

    skill_mod = importlib.import_module(f"skills.{skill}")
    prompt_file = skill_mod.PROMPT_FILE
    prompt_text = (PROMPTS_DIR / prompt_file).read_text(encoding="utf-8")

    target_words = duration_min * CHINESE_WORDS_PER_MINUTE
    filled = prompt_text.format_map(
        {
            "book_title": metadata.title or "未命名",
            "book_author": metadata.author or "未知",
            "book_type": analysis.book_type,
            "summary": analysis.summary or "(暂无)",
            "core_themes": _bullets(analysis.core_themes),
            "key_insights": _bullets(analysis.key_insights),
            "quotes": _bullets(analysis.quotes),
            "duration_min": duration_min,
            "target_words": target_words,
        }
    )

    client = llm or LLM()
    resp = client.chat([LLMMessage(role="user", content=filled)])

    sections = _parse_sections(resp.text)
    return _build_script(skill, duration_min, sections)


# ---------------------------------------------------------------------------
# 占位符辅助
# ---------------------------------------------------------------------------

def _bullets(items: list[str]) -> str:
    if not items:
        return "(无)"
    return "\n".join(f"- {x}" for x in items)


# ---------------------------------------------------------------------------
# 响应解析
# ---------------------------------------------------------------------------

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _parse_sections(raw: str) -> list[ScriptSection]:
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ScriptGenError(
            f"LLM 返回不是合法 JSON: {e}\n--- 原始返回(截断) ---\n{raw[:500]}"
        ) from e

    if not isinstance(data, dict):
        raise ScriptGenError(f"LLM 返回 JSON 不是对象: {type(data).__name__}")

    sections_raw = data.get("sections")
    if not isinstance(sections_raw, list) or not sections_raw:
        raise ScriptGenError("LLM 返回缺少非空 sections 数组")

    sections: list[ScriptSection] = []
    for i, item in enumerate(sections_raw, start=1):
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        sections.append(
            ScriptSection(
                id=_coerce_int(item.get("id"), default=i),
                title=str(item.get("title", "")).strip(),
                text=text,
                emotion=_coerce_emotion(item.get("emotion")),
                pause_before_ms=_coerce_pause(item.get("pause_before_ms"), default=0),
                pause_after_ms=_coerce_pause(item.get("pause_after_ms"), default=800),
                duration_estimate_sec=_estimate_duration_sec(text),
            )
        )

    if not sections:
        raise ScriptGenError("sections 数组解析后为空")
    return sections


def _extract_json(raw: str) -> str:
    raw = raw.strip()
    m = _CODE_FENCE_RE.match(raw)
    if m:
        return m.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        return raw[start : end + 1]
    return raw


def _coerce_int(value, *, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_pause(value, *, default: int) -> int:
    n = _coerce_int(value, default=default)
    return max(0, min(2000, n))


def _coerce_emotion(value) -> Emotion:
    if isinstance(value, str) and value in VALID_EMOTIONS:
        return value  # type: ignore[return-value]
    return "neutral"


def _estimate_duration_sec(text: str) -> float:
    """中文为主时按 CHINESE_WORDS_PER_MINUTE 估算。"""
    char_count = sum(1 for c in text if not c.isspace())
    if char_count <= 0:
        return 0.0
    return round(char_count / CHINESE_WORDS_PER_MINUTE * 60, 2)


def _build_script(
    skill: SkillName, duration_min: int, sections: list[ScriptSection]
) -> Script:
    total_words = sum(
        sum(1 for c in s.text if not c.isspace()) for s in sections
    )
    total_sec = sum(s.duration_estimate_sec for s in sections)
    total_sec += sum((s.pause_before_ms + s.pause_after_ms) / 1000 for s in sections)
    return Script(
        skill_used=skill,
        duration_target_min=duration_min,
        sections=sections,
        total_words=total_words,
        estimated_duration_sec=round(total_sec, 2),
    )
