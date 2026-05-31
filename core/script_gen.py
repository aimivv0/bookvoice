"""Layer 4: Script Generator - 脚本生成。

(BookAnalysis, BookMetadata, SkillName, duration_min) → Script

工作流:
  1. 按 skill_name 找对应 skills 模块,取 PROMPT_FILE
  2. 加载 prompts/<file>,用 BookAnalysis + metadata 字段填占位符
  3. 调 LLM,解析 JSON 构造 Script
  4. 估算每段时长(中文 280 字/分钟,见 config.yaml)

depth 参数:
  - "overview"  → 使用 prompts/overview.txt,5 段,约 15-20 min
  - "standard"  → 使用 skills/<skill>.txt(原有行为)
  - "custom"    → 同 standard,但 duration_min 由调用方指定
  - "deep"      → 使用 prompts/deep_part1.txt + deep_part2.txt 两次调用,12 段,约 60-90 min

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
    Chapter,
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
    depth: str = "standard",
) -> Script:
    """按指定 depth/SKILL 生成 Script。

    Args:
        analysis: Analyzer 输出
        metadata: Parser 输出的元数据(取 title/author)
        skill: route() 选出的 SKILL 名
        duration_min: 目标时长(分钟)
        llm: 可选注入(测试用)
        depth: "overview" | "standard" | "custom" | "deep"
    """
    client = llm or LLM()

    if depth == "overview":
        return _generate_overview(analysis, metadata, duration_min, llm=client)
    if depth == "deep":
        return _generate_deep(analysis, metadata, duration_min, llm=client)

    # standard / custom — existing skill-based behavior
    if skill not in VALID_SKILLS:
        raise ScriptGenError(
            f"未知 SKILL: {skill!r},合法值: {VALID_SKILLS}"
        )

    skill_mod = importlib.import_module(f"skills.{skill}")
    prompt_file = skill_mod.PROMPT_FILE
    return _run_single_call(
        analysis, metadata, duration_min, PROMPTS_DIR / prompt_file, llm=client
    )


# ---------------------------------------------------------------------------
# 深度模式入口
# ---------------------------------------------------------------------------

def _generate_overview(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int,
    *,
    llm: LLM,
) -> Script:
    sections = _run_single_call(
        analysis, metadata, duration_min, PROMPTS_DIR / "overview.txt", llm=llm
    )
    return sections


def _generate_deep(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int,
    *,
    llm: LLM,
) -> Script:
    """两次 LLM 调用生成精读脚本(各约 duration_min/2 分钟)。"""
    half_min = max(15, duration_min // 2)

    # ---- Part 1 ----
    target_words_1 = half_min * CHINESE_WORDS_PER_MINUTE
    prompt1_text = (PROMPTS_DIR / "deep_part1.txt").read_text(encoding="utf-8")
    filled1 = _fill_prompt(prompt1_text, analysis, metadata, half_min, target_words_1)
    max_tokens_1 = min(32768, max(6000, int(target_words_1 * 3)))
    resp1 = llm.chat([LLMMessage(role="user", content=filled1)], max_tokens=max_tokens_1)

    sections1, part1_summary = _parse_sections_with_summary(resp1.text)

    # ---- Part 2 ----
    target_words_2 = half_min * CHINESE_WORDS_PER_MINUTE
    prompt2_text = (PROMPTS_DIR / "deep_part2.txt").read_text(encoding="utf-8")
    filled2 = _fill_prompt(
        prompt2_text, analysis, metadata, half_min, target_words_2,
        extra={"part1_summary": part1_summary},
    )
    max_tokens_2 = min(32768, max(6000, int(target_words_2 * 3)))
    resp2 = llm.chat([LLMMessage(role="user", content=filled2)], max_tokens=max_tokens_2)

    sections2 = _parse_sections(resp2.text)

    all_sections = sections1 + sections2
    return _build_script("storyteller", duration_min, all_sections)


# ---------------------------------------------------------------------------
# 核心：单次调用
# ---------------------------------------------------------------------------

def _run_single_call(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int,
    prompt_path: Path,
    *,
    llm: LLM,
) -> Script:
    prompt_text = prompt_path.read_text(encoding="utf-8")
    target_words = duration_min * CHINESE_WORDS_PER_MINUTE
    filled = _fill_prompt(prompt_text, analysis, metadata, duration_min, target_words)
    max_tokens = min(32768, max(6000, int(target_words * 3)))
    resp = llm.chat([LLMMessage(role="user", content=filled)], max_tokens=max_tokens)
    sections = _parse_sections(resp.text)
    # Determine skill from path name for Script.skill_used
    skill_name = prompt_path.stem  # e.g. "analyst", "overview", "deep_part1"
    if skill_name.startswith("deep"):
        skill_name = "storyteller"
    return _build_script(skill_name, duration_min, sections)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 占位符辅助
# ---------------------------------------------------------------------------

def _fill_prompt(
    template: str,
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int,
    target_words: int,
    extra: dict | None = None,
) -> str:
    mapping: dict = {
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
    if extra:
        mapping.update(extra)
    return template.format_map(mapping)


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
    except json.JSONDecodeError:
        repaired = _repair_json(cleaned)
        try:
            data = json.loads(repaired)
        except json.JSONDecodeError as e:
            raise ScriptGenError(
                f"LLM 返回不是合法 JSON: {e}\n--- 原始返回(截断) ---\n{raw[:500]}"
            ) from e

    if not isinstance(data, dict):
        raise ScriptGenError(f"LLM 返回 JSON 不是对象: {type(data).__name__}")

    sections_raw = data.get("sections")
    if not isinstance(sections_raw, list) or not sections_raw:
        raise ScriptGenError("LLM 返回缺少非空 sections 数组")

    return _build_sections(sections_raw)


def _parse_sections_with_summary(raw: str) -> tuple[list[ScriptSection], str]:
    """Parse deep_part1 response — returns (sections, part1_summary)."""
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        repaired = _repair_json(cleaned)
        try:
            data = json.loads(repaired)
        except json.JSONDecodeError as e:
            raise ScriptGenError(
                f"LLM 返回不是合法 JSON: {e}\n--- 原始返回(截断) ---\n{raw[:500]}"
            ) from e

    if not isinstance(data, dict):
        raise ScriptGenError(f"LLM 返回 JSON 不是对象: {type(data).__name__}")

    sections_raw = data.get("sections")
    if not isinstance(sections_raw, list) or not sections_raw:
        raise ScriptGenError("LLM 返回缺少非空 sections 数组")

    sections = _build_sections(sections_raw)

    # Extract part1_summary; fall back to auto-generated summary from sections
    part1_summary = str(data.get("part1_summary", "")).strip()
    if not part1_summary:
        part1_summary = _auto_summary(sections)

    return sections, part1_summary


def _auto_summary(sections: list[ScriptSection]) -> str:
    """Fallback: build summary from section titles + first 80 chars each."""
    lines = []
    for s in sections:
        excerpt = s.text[:80].replace("\n", " ").strip()
        lines.append(f"【{s.title}】{excerpt}…")
    return "\n".join(lines)


def _build_sections(sections_raw: list) -> list[ScriptSection]:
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
                speaker=str(item.get("speaker", "")).strip(),
            )
        )
    if not sections:
        raise ScriptGenError("sections 数组解析后为空")
    return sections


def generate_podcast(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int,
    *,
    llm: LLM | None = None,
) -> Script:
    """Generate a two-host podcast dialogue script using prompts/podcast.txt."""
    client = llm or LLM()
    prompt_path = PROMPTS_DIR / "podcast.txt"
    target_sections = max(16, min(28, duration_min))  # ~1 section per minute
    prompt_text = prompt_path.read_text(encoding="utf-8")
    target_words = duration_min * CHINESE_WORDS_PER_MINUTE
    filled = prompt_text.format_map({
        "book_title":    metadata.title  or "未命名",
        "book_author":   metadata.author or "未知",
        "book_type":     analysis.book_type,
        "summary":       analysis.summary or "(暂无)",
        "core_themes":   _bullets(analysis.core_themes),
        "key_insights":  _bullets(analysis.key_insights),
        "quotes":        _bullets(analysis.quotes),
        "duration_min":  duration_min,
        "target_sections": target_sections,
    })
    max_tokens = min(32768, max(6000, int(target_words * 3)))
    resp = client.chat([LLMMessage(role="user", content=filled)], max_tokens=max_tokens)
    sections = _parse_sections(resp.text)
    return _build_script("storyteller", duration_min, sections)


def generate_chapter_detail(
    chapter: Chapter,
    analysis: BookAnalysis,
    metadata: BookMetadata,
    duration_min: int = 10,
    *,
    llm: LLM | None = None,
) -> Script:
    """Generate a detailed per-chapter script (~10 min per chapter)."""
    client = llm or LLM()
    prompt_path = PROMPTS_DIR / "chapter_detail.txt"
    prompt_text = prompt_path.read_text(encoding="utf-8")

    target_words = duration_min * CHINESE_WORDS_PER_MINUTE
    themes_text = "\n".join(f"- {t}" for t in analysis.core_themes) if analysis.core_themes else "（无）"

    # Trim chapter text to fit context (~6000 chars max)
    chapter_text = chapter.content[:6000]
    if len(chapter.content) > 6000:
        chapter_text += "\n\n[...本章余下内容已省略...]"

    filled = prompt_text.format_map({
        "chapter_index": chapter.index,
        "chapter_title": chapter.title or f"第{chapter.index}章",
        "target_words":  target_words,
        "duration_min":  duration_min,
        "book_title":    metadata.title  or "未命名",
        "book_author":   metadata.author or "未知",
        "book_type":     analysis.book_type,
        "summary":       analysis.summary or "（无摘要）",
        "core_themes":   themes_text,
        "chapter_text":  chapter_text,
    })

    max_tokens = min(16000, max(3000, int(target_words * 3)))
    resp = client.chat([LLMMessage(role="user", content=filled)], max_tokens=max_tokens)
    sections = _parse_sections(resp.text)
    return _build_script("analyst", duration_min, sections)


def _repair_json(raw: str) -> str:
    """Close unclosed braces/brackets and strings in a truncated JSON string."""
    stack: list[str] = []
    in_string = False
    i = 0
    while i < len(raw):
        c = raw[i]
        if in_string:
            if c == '\\':
                i += 2
                continue
            if c == '"':
                in_string = False
        else:
            if c == '"':
                in_string = True
            elif c == '{':
                stack.append('}')
            elif c == '[':
                stack.append(']')
            elif c in ('}', ']') and stack and stack[-1] == c:
                stack.pop()
        i += 1
    suffix = ('"' if in_string else '') + ''.join(reversed(stack))
    return raw + suffix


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
    skill: str, duration_min: int, sections: list[ScriptSection]
) -> Script:
    total_words = sum(
        sum(1 for c in s.text if not c.isspace()) for s in sections
    )
    total_sec = sum(s.duration_estimate_sec for s in sections)
    total_sec += sum((s.pause_before_ms + s.pause_after_ms) / 1000 for s in sections)
    return Script(
        skill_used=skill,  # type: ignore[arg-type]
        duration_target_min=duration_min,
        sections=sections,
        total_words=total_words,
        estimated_duration_sec=round(total_sec, 2),
    )
