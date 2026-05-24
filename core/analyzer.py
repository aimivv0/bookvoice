"""Layer 2: Analyzer - 书籍分析。

ParsedBook → BookAnalysis

- 短书(<= LONG_BOOK_THRESHOLD 字):全文 + 章节标题一次性丢给 LLM
- 长书:抽样截断(前 N 章 + 末章,总字数 ≤ SAMPLE_WORDS_CAP)
- MapReduce 完整版留到 P2(systemPatterns.md 已记)

依赖:`prompts/analyzer.txt`,变量 {book_title} / {book_author} / {book_content}。
LLM 必须返回严格 JSON,本模块负责剥围栏、校验枚举、clip 置信度。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import get_args

from core.llm import LLM
from core.schemas import BookAnalysis, BookType, LLMMessage, ParsedBook

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyzer.txt"

LONG_BOOK_THRESHOLD = 50_000  # 字。超过走抽样,与 config.yaml: analyzer.mapreduce_threshold_words 对齐
SAMPLE_WORDS_CAP = 30_000  # 长书抽样总字数上限

VALID_BOOK_TYPES: tuple[str, ...] = get_args(BookType)


class AnalyzerError(Exception):
    """Analyzer 异常基类。"""


def analyze(book: ParsedBook, llm: LLM | None = None) -> BookAnalysis:
    """分析 ParsedBook → BookAnalysis。

    Args:
        book: Layer 1 Parser 输出
        llm: 可选注入 LLM 客户端(测试用)。None 时按环境变量构造默认 LLM()
    """
    client = llm or LLM()
    content = _build_book_content(book)
    prompt = _load_prompt().format_map(
        {
            "book_title": book.metadata.title or "未命名",
            "book_author": book.metadata.author or "未知",
            "book_content": content,
        }
    )
    resp = client.chat([LLMMessage(role="user", content=prompt)])
    return _parse_response(resp.text)


# ---------------------------------------------------------------------------
# 内容组装
# ---------------------------------------------------------------------------

def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _build_book_content(book: ParsedBook) -> str:
    total = _estimate_word_count(book)
    if total <= LONG_BOOK_THRESHOLD:
        return _full_text(book)
    return _sampled_text(book, SAMPLE_WORDS_CAP)


def _full_text(book: ParsedBook) -> str:
    if not book.chapters:
        return book.raw_text
    parts = [
        f"## 第 {ch.index} 章 {ch.title}\n\n{ch.content}" for ch in book.chapters
    ]
    return "\n\n".join(parts)


def _sampled_text(book: ParsedBook, cap: int) -> str:
    """抽样:前几章塞到 front_quota,留 last_quota 给末章,中间标省略。"""
    if not book.chapters:
        return _truncate(book.raw_text, cap)
    if len(book.chapters) == 1:
        return _truncate(_full_text(book), cap)

    last_ch = book.chapters[-1]
    last_quota = max(cap // 4, 1)
    front_quota = cap - last_quota

    front_parts: list[str] = []
    consumed = 0
    for ch in book.chapters[:-1]:
        chunk = f"## 第 {ch.index} 章 {ch.title}\n\n{ch.content}"
        ch_words = ch.word_count or len(ch.content)
        if consumed + ch_words > front_quota:
            remaining = front_quota - consumed
            if remaining > 0:
                front_parts.append(_truncate(chunk, remaining))
            break
        front_parts.append(chunk)
        consumed += ch_words

    last_part = _truncate(
        f"## 第 {last_ch.index} 章 {last_ch.title}\n\n{last_ch.content}",
        last_quota,
    )
    return (
        "\n\n".join(front_parts)
        + "\n\n[... 中间章节略 ...]\n\n"
        + last_part
    )


def _truncate(text: str, word_cap: int) -> str:
    """按近似字数截断。中文为主时 1 字 ≈ 1 char,留 1.5x 余量给英文混排。"""
    char_cap = max(int(word_cap * 1.5), 1)
    if len(text) <= char_cap:
        return text
    return text[:char_cap] + "..."


def _estimate_word_count(book: ParsedBook) -> int:
    if book.metadata.word_count:
        return book.metadata.word_count
    if book.chapters:
        s = sum(ch.word_count for ch in book.chapters)
        if s:
            return s
        return sum(len(ch.content) for ch in book.chapters)
    return len(book.raw_text)


# ---------------------------------------------------------------------------
# JSON 解析与校验
# ---------------------------------------------------------------------------

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _parse_response(raw: str) -> BookAnalysis:
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise AnalyzerError(
            f"LLM 返回不是合法 JSON: {e}\n--- 原始返回(截断) ---\n{raw[:500]}"
        ) from e

    if not isinstance(data, dict):
        raise AnalyzerError(f"LLM 返回 JSON 不是对象: {type(data).__name__}")

    return BookAnalysis(
        book_type=_coerce_book_type(data.get("book_type")),
        confidence=_coerce_confidence(data.get("confidence")),
        summary=str(data.get("summary", "")).strip(),
        core_themes=_coerce_str_list(data.get("core_themes")),
        key_insights=_coerce_str_list(data.get("key_insights")),
        quotes=_coerce_str_list(data.get("quotes")),
        key_chapters=_coerce_int_list(data.get("key_chapters")),
    )


def _extract_json(raw: str) -> str:
    """剥掉 ```json``` 围栏或前后多余文本,只留对象主体。"""
    raw = raw.strip()
    m = _CODE_FENCE_RE.match(raw)
    if m:
        return m.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        return raw[start : end + 1]
    return raw


def _coerce_book_type(value) -> BookType:
    if isinstance(value, str) and value in VALID_BOOK_TYPES:
        return value  # type: ignore[return-value]
    return "general"


def _coerce_confidence(value) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, f))


def _coerce_str_list(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


def _coerce_int_list(value) -> list[int]:
    if not isinstance(value, list):
        return []
    out: list[int] = []
    for x in value:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            pass
    return out
