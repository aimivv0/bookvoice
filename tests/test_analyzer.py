"""Analyzer 单元测试。

不依赖真实 LLM / 网络。注入 mock LLM 客户端，断言:
- 短书走单次路径（LLM 收到全文）
- 长书走 MapReduce 路径（map × N + reduce × 1）
- _chunk_book 切分逻辑
- JSON 解析容错（纯 JSON / code fence / 前后多余文本）
- book_type 兜底为 general
- confidence clip 到 [0, 1]
- LLM 返回非 JSON / 非对象时抛 AnalyzerError
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest

from core.analyzer import (
    CHUNK_WORDS,
    LONG_BOOK_THRESHOLD,
    MAX_CHUNKS,
    AnalyzerError,
    _chunk_book,
    _map_chunks,
    analyze,
)
from core.schemas import (
    BookMetadata,
    Chapter,
    LLMResponse,
    ParsedBook,
)


# ---------------------------------------------------------------------------
# Fake LLM（支持多轮，逐次返回不同文本）
# ---------------------------------------------------------------------------

@dataclass
class FakeLLM:
    """记录每次调用的消息，支持预设多轮返回值。"""

    return_text: str | None = None         # 单轮固定返回
    return_sequence: list[str] = field(default_factory=list)  # 多轮顺序返回
    calls: list[list] = field(default_factory=list)

    def chat(self, messages, *, system=None, temperature=0.7, max_tokens=4096):
        self.calls.append(messages)
        if self.return_sequence:
            text = self.return_sequence[len(self.calls) - 1] if len(self.calls) <= len(self.return_sequence) else self.return_sequence[-1]
        else:
            text = self.return_text or ""
        return LLMResponse(text=text, input_tokens=100, output_tokens=50, model="fake")


def _good_json() -> str:
    return json.dumps(
        {
            "book_type": "business",
            "confidence": 0.92,
            "summary": "一句话总结",
            "core_themes": ["主题1", "主题2", "主题3"],
            "key_insights": ["洞察 A", "洞察 B"],
            "quotes": ["金句 1", "金句 2"],
            "key_chapters": [1, 3],
        },
        ensure_ascii=False,
    )


def _chunk_json(chapter_range: str = "第1块") -> str:
    return json.dumps(
        {
            "chapter_range": chapter_range,
            "summary": f"{chapter_range}摘要",
            "key_points": ["观点1", "观点2"],
            "quotes": ["金句"],
        },
        ensure_ascii=False,
    )


def _make_book(word_count: int, n_chapters: int = 3) -> ParsedBook:
    per_ch = max(word_count // n_chapters, 1)
    chs = [
        Chapter(
            index=i + 1,
            title=f"第 {i + 1} 章",
            content="内容" * (per_ch // 2 + 1),
            word_count=per_ch,
        )
        for i in range(n_chapters)
    ]
    return ParsedBook(
        metadata=BookMetadata(title="测试书", author="作者", word_count=word_count),
        chapters=chs,
        raw_text="",
    )


def _short_book() -> ParsedBook:
    return _make_book(word_count=3000, n_chapters=3)


def _long_book(n_chapters: int = 10) -> ParsedBook:
    return _make_book(word_count=LONG_BOOK_THRESHOLD * 2, n_chapters=n_chapters)


# ---------------------------------------------------------------------------
# 短书路径：单次调用
# ---------------------------------------------------------------------------

def test_short_book_returns_book_analysis():
    llm = FakeLLM(return_text=_good_json())
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "business"
    assert result.confidence == 0.92
    assert result.summary == "一句话总结"
    assert result.core_themes == ["主题1", "主题2", "主题3"]
    assert result.key_insights == ["洞察 A", "洞察 B"]
    assert result.quotes == ["金句 1", "金句 2"]
    assert result.key_chapters == [1, 3]


def test_short_book_single_llm_call():
    """短书路径只调 LLM 一次。"""
    llm = FakeLLM(return_text=_good_json())
    analyze(_short_book(), llm=llm)
    assert len(llm.calls) == 1


def test_short_book_sends_full_content():
    llm = FakeLLM(return_text=_good_json())
    book = _short_book()
    analyze(book, llm=llm)
    prompt = llm.calls[0][0].content
    assert "第 1 章" in prompt
    assert "第 2 章" in prompt
    assert "第 3 章" in prompt
    assert "测试书" in prompt
    assert "作者" in prompt


def test_metadata_defaults_when_missing():
    book = ParsedBook(
        metadata=BookMetadata(title="", author="", word_count=100),
        chapters=[Chapter(index=1, title="c", content="x" * 100, word_count=100)],
        raw_text="",
    )
    llm = FakeLLM(return_text=_good_json())
    analyze(book, llm=llm)
    prompt = llm.calls[0][0].content
    assert "未命名" in prompt
    assert "未知" in prompt


# ---------------------------------------------------------------------------
# _chunk_book 切分逻辑
# ---------------------------------------------------------------------------

def test_chunk_book_short_book_single_chunk():
    """短书（< CHUNK_WORDS）应只产生 1 块。"""
    book = _make_book(word_count=1000, n_chapters=2)
    chunks = _chunk_book(book)
    assert len(chunks) == 1


def test_chunk_book_long_book_multiple_chunks():
    """长书应产生多块。"""
    book = _make_book(word_count=LONG_BOOK_THRESHOLD * 3, n_chapters=20)
    chunks = _chunk_book(book)
    assert len(chunks) > 1


def test_chunk_book_respects_max_chunks():
    """块数不超过 MAX_CHUNKS。"""
    book = _make_book(word_count=LONG_BOOK_THRESHOLD * 5, n_chapters=50)
    chunks = _chunk_book(book)
    assert len(chunks) <= MAX_CHUNKS


def test_chunk_book_no_chapters_falls_back_to_split():
    """无章节结构时按 raw_text 切分。"""
    book = ParsedBook(
        metadata=BookMetadata(title="无章节书", word_count=CHUNK_WORDS * 3),
        chapters=[],
        raw_text="字" * (CHUNK_WORDS * 3),
    )
    chunks = _chunk_book(book)
    assert len(chunks) >= 2


def test_chunk_book_content_preserved():
    """所有章节内容都应出现在 chunks 里（不丢失）。"""
    n = 5
    book = _make_book(word_count=LONG_BOOK_THRESHOLD * 2, n_chapters=n)
    chunks = _chunk_book(book)
    combined = "\n".join(chunks)
    for i in range(1, n + 1):
        assert f"第 {i} 章" in combined


# ---------------------------------------------------------------------------
# 长书路径：MapReduce
# ---------------------------------------------------------------------------

def test_long_book_triggers_mapreduce():
    """字数 > 阈值时 LLM 被调用多次（map + reduce）。"""
    n_chapters = 5
    book = _long_book(n_chapters=n_chapters)
    chunks = _chunk_book(book)
    n_chunks = len(chunks)

    # 准备足够多的 chunk 返回 + 1 个 reduce 返回
    sequence = [_chunk_json(f"第{i+1}块") for i in range(n_chunks)] + [_good_json()]
    llm = FakeLLM(return_sequence=sequence)

    result = analyze(book, llm=llm)
    # map × n_chunks + reduce × 1
    assert len(llm.calls) == n_chunks + 1
    assert result.book_type == "business"


def test_long_book_reduce_gets_all_summaries():
    """reduce 阶段收到的 prompt 应包含所有 map 块的摘要内容。"""
    n_chapters = 4
    book = _long_book(n_chapters=n_chapters)
    chunks = _chunk_book(book)
    n_chunks = len(chunks)

    sequence = [_chunk_json(f"第{i+1}块") for i in range(n_chunks)] + [_good_json()]
    llm = FakeLLM(return_sequence=sequence)

    analyze(book, llm=llm)

    # 最后一次调用是 reduce，其 prompt 应包含所有块摘要
    reduce_prompt = llm.calls[-1][0].content
    assert "段落 1" in reduce_prompt
    assert f"段落 {n_chunks}" in reduce_prompt
    assert "摘要" in reduce_prompt


def test_long_book_map_chunk_failure_graceful():
    """map 阶段某块返回非 JSON 时不中断，继续 reduce。"""
    book = _long_book(n_chapters=3)
    chunks = _chunk_book(book)
    n_chunks = len(chunks)

    # 第 1 块返回坏 JSON
    sequence = ["这不是 JSON", *[_chunk_json() for _ in range(n_chunks - 1)], _good_json()]
    llm = FakeLLM(return_sequence=sequence)

    result = analyze(book, llm=llm)
    assert result.book_type == "business"  # reduce 仍然成功


# ---------------------------------------------------------------------------
# JSON 解析容错
# ---------------------------------------------------------------------------

def test_json_with_code_fence():
    llm = FakeLLM(return_text=f"```json\n{_good_json()}\n```")
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "business"


def test_json_with_plain_fence():
    llm = FakeLLM(return_text=f"```\n{_good_json()}\n```")
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "business"


def test_json_with_surrounding_text():
    llm = FakeLLM(return_text=f"好的，分析如下:\n{_good_json()}\n希望有帮助。")
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "business"


# ---------------------------------------------------------------------------
# 字段校验与兜底
# ---------------------------------------------------------------------------

def test_invalid_book_type_falls_back_to_general():
    bad = json.dumps({"book_type": "magic", "confidence": 0.8, "summary": "x"}, ensure_ascii=False)
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "general"


def test_confidence_clipped_high():
    bad = json.dumps({"book_type": "fiction", "confidence": 1.5}, ensure_ascii=False)
    result = analyze(_short_book(), llm=FakeLLM(return_text=bad))
    assert result.confidence == 1.0


def test_confidence_clipped_low():
    bad = json.dumps({"book_type": "fiction", "confidence": -0.3}, ensure_ascii=False)
    result = analyze(_short_book(), llm=FakeLLM(return_text=bad))
    assert result.confidence == 0.0


def test_confidence_invalid_type_defaults_zero():
    bad = json.dumps({"book_type": "fiction", "confidence": "high"}, ensure_ascii=False)
    result = analyze(_short_book(), llm=FakeLLM(return_text=bad))
    assert result.confidence == 0.0


def test_missing_optional_fields_default_empty():
    minimal = json.dumps({"book_type": "fiction", "confidence": 0.7}, ensure_ascii=False)
    result = analyze(_short_book(), llm=FakeLLM(return_text=minimal))
    assert result.core_themes == []
    assert result.key_insights == []
    assert result.quotes == []
    assert result.key_chapters == []
    assert result.summary == ""


def test_key_chapters_filters_non_int():
    bad = json.dumps(
        {"book_type": "fiction", "confidence": 0.7, "key_chapters": [1, "two", 3, None, 5.0]},
        ensure_ascii=False,
    )
    result = analyze(_short_book(), llm=FakeLLM(return_text=bad))
    assert result.key_chapters == [1, 3, 5]


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_llm_returns_non_json_raises():
    llm = FakeLLM(return_text="抱歉我不理解你的请求。")
    with pytest.raises(AnalyzerError, match="JSON"):
        analyze(_short_book(), llm=llm)


def test_llm_returns_json_array_raises():
    llm = FakeLLM(return_text="[1, 2, 3]")
    with pytest.raises(AnalyzerError, match="JSON"):
        analyze(_short_book(), llm=llm)
