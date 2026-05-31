"""core/notes_gen.py — Generate rich Markdown reading notes from BookAnalysis.

Produces a structured .md file optimized for long-term review and recall.
Uses the same LLM as the script generator.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from core.llm import LLM
from core.schemas import BookAnalysis, BookMetadata, LLMMessage

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "notes.txt"


class NotesGenError(Exception):
    """Notes generation failure."""


def generate_notes(
    analysis: BookAnalysis,
    metadata: BookMetadata,
    llm: LLM | None = None,
) -> str:
    """Generate Markdown reading notes from book analysis.

    Returns the Markdown string (does NOT write to disk — caller decides path).
    """
    client = llm or LLM()
    prompt_tpl = PROMPT_PATH.read_text(encoding="utf-8")

    themes_text  = "\n".join(f"- {t}" for t in analysis.core_themes)  if analysis.core_themes  else "（无）"
    insights_text= "\n".join(f"- {i}" for i in analysis.key_insights) if analysis.key_insights else "（无）"
    quotes_text  = "\n".join(f"- {q}" for q in analysis.quotes)       if analysis.quotes        else "（无）"

    prompt = prompt_tpl.format_map({
        "book_title":    metadata.title  or "未命名",
        "book_author":   metadata.author or "未知",
        "book_type":     analysis.book_type,
        "source_format": metadata.source_format or "txt",
        "chapter_count": "（未知）",
        "word_count":    f"{metadata.word_count:,}" if metadata.word_count else "（未知）",
        "generated_at":  datetime.now().strftime("%Y年%m月%d日 %H:%M"),
        "summary":       analysis.summary or "（无摘要）",
        "core_themes":   themes_text,
        "key_insights":  insights_text,
        "quotes":        quotes_text,
    })

    resp = client.chat([LLMMessage(role="user", content=prompt)])
    raw = resp.text.strip()

    # Strip accidental code fences if LLM wraps in ```markdown
    raw = _strip_md_fence(raw)
    raw = _strip_preamble(raw)
    if not raw:
        raise NotesGenError("LLM 返回了空的笔记内容")

    return raw


def _strip_preamble(text: str) -> str:
    """Remove common LLM conversational openers before the first # heading."""
    # If text starts with a # heading, it's already clean
    if text.startswith('#'):
        return text
    # Find the first markdown heading and strip everything before it
    m = re.search(r'^(#{1,3}\s)', text, re.MULTILINE)
    if m:
        return text[m.start():].strip()
    return text


def _strip_md_fence(text: str) -> str:
    """Remove ```markdown ... ``` or ``` ... ``` wrappers if present."""
    pattern = re.compile(r"^\s*```(?:markdown)?\s*(.*?)\s*```\s*$", re.DOTALL)
    m = pattern.match(text)
    return m.group(1).strip() if m else text
