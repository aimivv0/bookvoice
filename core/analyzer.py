"""Layer 2: Analyzer - 书籍分析。

ParsedBook → BookAnalysis

策略：
- 短书（<= LONG_BOOK_THRESHOLD 字）：全文一次调 LLM
- 长书：MapReduce
    Map：按章节边界切分（每块 <= CHUNK_WORDS），逐块提炼摘要/观点/金句
    Reduce：把所有块的摘要拼成结构化文本，再调一次 LLM 产出最终 BookAnalysis

这样无论多长的书都能完整覆盖，不会截断。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

from core.llm import LLM
from core.schemas import BookAnalysis, BookType, LLMMessage, ParsedBook

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyzer.txt"
MAP_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyzer_map.txt"

LONG_BOOK_THRESHOLD = 50_000   # 字。超过走 MapReduce
CHUNK_WORDS = 8_000             # 每块上限（字）
MAX_CHUNKS = 30                 # 超过时合并小块，避免太多 LLM 调用

VALID_BOOK_TYPES: tuple[str, ...] = get_args(BookType)


class AnalyzerError(Exception):
    """Analyzer 异常基类。"""


@dataclass
class ChunkSummary:
    chapter_range: str
    summary: str
    key_points: list[str]
    quotes: list[str]


# ---------------------------------------------------------------------------
# 公开入口
# ---------------------------------------------------------------------------

def analyze(book: ParsedBook, llm: LLM | None = None) -> BookAnalysis:
    """分析 ParsedBook → BookAnalysis。

    Args:
        book: Layer 1 Parser 输出
        llm: 可选注入 LLM 客户端（测试用）。None 时按环境变量构造默认 LLM()
    """
    client = llm or LLM()
    total = _estimate_word_count(book)

    if total <= LONG_BOOK_THRESHOLD:
        return _analyze_direct(book, client)
    return _analyze_mapreduce(book, client)


# ---------------------------------------------------------------------------
# 短书路径：单次调用
# ---------------------------------------------------------------------------

def _analyze_direct(book: ParsedBook, llm: LLM) -> BookAnalysis:
    content = _full_text(book)
    prompt = _load_prompt().format_map(
        {
            "book_title": book.metadata.title or "未命名",
            "book_author": book.metadata.author or "未知",
            "book_content": content,
        }
    )
    resp = llm.chat([LLMMessage(role="user", content=prompt)])
    return _parse_response(resp.text)


# ---------------------------------------------------------------------------
# 长书路径：MapReduce
# ---------------------------------------------------------------------------

def _analyze_mapreduce(book: ParsedBook, llm: LLM) -> BookAnalysis:
    """Map 每个 chunk → ChunkSummary，然后 Reduce 为 BookAnalysis。"""
    chunks = _chunk_book(book)
    summaries = _map_chunks(chunks, book, llm)
    reduce_content = _build_reduce_content(summaries)

    prompt = _load_prompt().format_map(
        {
            "book_title": book.metadata.title or "未命名",
            "book_author": book.metadata.author or "未知",
            "book_content": reduce_content,
        }
    )
    resp = llm.chat([LLMMessage(role="user", content=prompt)])
    return _parse_response(resp.text)


def _chunk_book(book: ParsedBook) -> list[str]:
    """按章节边界切分全书，每块 <= CHUNK_WORDS 字，共不超过 MAX_CHUNKS 块。

    策略：贪婪打包——相邻小章节合并进同一块，直到达到 CHUNK_WORDS 上限。
    单章超 CHUNK_WORDS 时再细分。返回 list[str]，每项是一块内容。
    """
    if not book.chapters:
        return _split_text(book.raw_text, CHUNK_WORDS)

    # 第一步：把超大章节细分，得到 (header, body) 扁平列表
    pieces: list[tuple[str, str]] = []
    for ch in book.chapters:
        header = f"第 {ch.index} 章 {ch.title}"
        if len(ch.content) <= CHUNK_WORDS:
            pieces.append((header, ch.content))
        else:
            sub_parts = _split_text(ch.content, CHUNK_WORDS)
            for i, part in enumerate(sub_parts, 1):
                pieces.append((f"{header}（{i}/{len(sub_parts)}）", part))

    # 第二步：贪婪打包——尽可能把小片段合并进同一块
    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for header, body in pieces:
        segment = f"## {header}\n\n{body}"
        seg_len = len(body)
        if current_len + seg_len > CHUNK_WORDS and current_parts:
            chunks.append("\n\n".join(current_parts))
            current_parts = [segment]
            current_len = seg_len
        else:
            current_parts.append(segment)
            current_len += seg_len

    if current_parts:
        chunks.append("\n\n".join(current_parts))

    # 第三步：若仍超过 MAX_CHUNKS，合并最小相邻对
    if len(chunks) > MAX_CHUNKS:
        chunks = _merge_chunks(chunks, MAX_CHUNKS)

    return chunks


def _map_chunks(
    chunks: list[str], book: ParsedBook, llm: LLM
) -> list[ChunkSummary]:
    """对每块内容调一次 LLM，返回 ChunkSummary 列表（保序）。"""
    map_prompt_tpl = MAP_PROMPT_PATH.read_text(encoding="utf-8")
    title = book.metadata.title or "未命名"
    author = book.metadata.author or "未知"
    summaries: list[ChunkSummary] = []

    for i, chunk in enumerate(chunks, 1):
        chapter_range = f"第 {i}/{len(chunks)} 块"
        prompt = map_prompt_tpl.format_map(
            {
                "book_title": title,
                "book_author": author,
                "chapter_range": chapter_range,
                "chunk_content": chunk,
            }
        )
        resp = llm.chat([LLMMessage(role="user", content=prompt)])
        summary = _parse_chunk_response(resp.text, chapter_range)
        summaries.append(summary)

    return summaries


def _build_reduce_content(summaries: list[ChunkSummary]) -> str:
    """把所有块摘要格式化为结构化文本，作为 reduce 阶段的 book_content 输入。"""
    lines = ["以下是全书按章节顺序提炼的内容摘要，请基于这些摘要进行综合分析：\n"]
    for i, s in enumerate(summaries, 1):
        lines.append(f"### 段落 {i}（{s.chapter_range}）")
        lines.append(f"摘要：{s.summary}")
        if s.key_points:
            lines.append("关键观点：")
            for kp in s.key_points:
                lines.append(f"  - {kp}")
        if s.quotes:
            lines.append("金句：")
            for q in s.quotes:
                lines.append(f"  · {q}")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 文本切分工具
# ---------------------------------------------------------------------------

def _split_text(text: str, max_chars: int) -> list[str]:
    """把长文本按字数切成若干块，尽量在段落边界处切。"""
    if len(text) <= max_chars:
        return [text]
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = start + max_chars
        if end >= len(text):
            parts.append(text[start:])
            break
        # 向前找换行切点
        cut = text.rfind("\n", start, end)
        if cut <= start:
            cut = end
        parts.append(text[start:cut])
        start = cut
    return parts


def _merge_chunks(chunks: list[str], target: int) -> list[str]:
    """把 chunks 列表合并到 target 个，每次合并相邻两个最小的。"""
    result = list(chunks)
    while len(result) > target:
        # 找最短的相邻对合并
        min_idx = min(range(len(result) - 1), key=lambda i: len(result[i]) + len(result[i + 1]))
        merged = result[min_idx] + "\n\n" + result[min_idx + 1]
        result = result[:min_idx] + [merged] + result[min_idx + 2:]
    return result


# ---------------------------------------------------------------------------
# 文本构建
# ---------------------------------------------------------------------------

def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _full_text(book: ParsedBook) -> str:
    if not book.chapters:
        return book.raw_text
    parts = [
        f"## 第 {ch.index} 章 {ch.title}\n\n{ch.content}" for ch in book.chapters
    ]
    return "\n\n".join(parts)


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
# JSON 解析：map 阶段
# ---------------------------------------------------------------------------

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _parse_chunk_response(raw: str, chapter_range: str) -> ChunkSummary:
    """解析 map 阶段 LLM 返回，容错处理。"""
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # 解析失败时构造一个最小合法摘要，不中断整个流程
        return ChunkSummary(
            chapter_range=chapter_range,
            summary=raw[:200].strip() or "(解析失败)",
            key_points=[],
            quotes=[],
        )
    if not isinstance(data, dict):
        return ChunkSummary(chapter_range=chapter_range, summary="(解析失败)", key_points=[], quotes=[])

    return ChunkSummary(
        chapter_range=str(data.get("chapter_range", chapter_range)),
        summary=str(data.get("summary", "")).strip(),
        key_points=_coerce_str_list(data.get("key_points")),
        quotes=_coerce_str_list(data.get("quotes")),
    )


# ---------------------------------------------------------------------------
# JSON 解析：reduce 阶段（原有逻辑）
# ---------------------------------------------------------------------------

def _parse_response(raw: str) -> BookAnalysis:
    cleaned = _extract_json(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise AnalyzerError(
            f"LLM 返回不是合法 JSON: {e}\n--- 原始返回（截断）---\n{raw[:500]}"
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
    """剥掉 ```json``` 围栏或前后多余文本，只留对象主体。"""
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
