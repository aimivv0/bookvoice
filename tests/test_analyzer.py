"""Analyzer 单元测试。

不依赖真实 LLM / 网络。注入 mock LLM 客户端,断言:
- 短书走单次路径(LLM 收到全文)
- 长书走抽样路径(LLM 收到截断 + 标记)
- JSON 解析容错(纯 JSON / code fence / 前后多余文本)
- book_type 兜底为 general
- confidence clip 到 [0, 1]
- LLM 返回非 JSON / 非对象时抛 AnalyzerError
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from core.analyzer import (
    LONG_BOOK_THRESHOLD,
    SAMPLE_WORDS_CAP,
    AnalyzerError,
    analyze,
)
from core.schemas import (
    BookMetadata,
    Chapter,
    LLMResponse,
    ParsedBook,
)


# ---------------------------------------------------------------------------
# Fake LLM
# ---------------------------------------------------------------------------

@dataclass
class FakeLLM:
    """记录调用参数 + 按预设返回。"""

    return_text: str
    last_messages: list = None  # type: ignore[assignment]
    last_system: str | None = None

    def chat(self, messages, *, system=None, temperature=0.7, max_tokens=4096):
        self.last_messages = messages
        self.last_system = system
        return LLMResponse(
            text=self.return_text,
            input_tokens=100,
            output_tokens=50,
            model="fake-model",
        )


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


def _short_book() -> ParsedBook:
    return ParsedBook(
        metadata=BookMetadata(title="测试书", author="某某", word_count=3000),
        chapters=[
            Chapter(index=1, title="开篇", content="开篇内容" * 100, word_count=400),
            Chapter(index=2, title="中段", content="中段内容" * 100, word_count=400),
            Chapter(index=3, title="收尾", content="收尾内容" * 100, word_count=400),
        ],
        raw_text="",
    )


def _long_book(total_words: int = 80_000, chapters: int = 10) -> ParsedBook:
    """构造一本超过阈值的长书。"""
    per_ch = total_words // chapters
    chs = [
        Chapter(
            index=i + 1,
            title=f"第 {i + 1} 章",
            content=("章节" + str(i + 1)) * (per_ch // 2),
            word_count=per_ch,
        )
        for i in range(chapters)
    ]
    return ParsedBook(
        metadata=BookMetadata(title="大书", author="作者", word_count=total_words),
        chapters=chs,
        raw_text="",
    )


# ---------------------------------------------------------------------------
# 正常路径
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


def test_short_book_sends_full_content_to_llm():
    llm = FakeLLM(return_text=_good_json())
    book = _short_book()
    analyze(book, llm=llm)

    prompt = llm.last_messages[0].content
    # 全文路径:三章标题都应出现
    assert "第 1 章 开篇" in prompt
    assert "第 2 章 中段" in prompt
    assert "第 3 章 收尾" in prompt
    # 占位符已填入
    assert "测试书" in prompt
    assert "某某" in prompt


def test_metadata_defaults_when_missing():
    """title/author 缺失时占位符回落默认值。"""
    book = ParsedBook(
        metadata=BookMetadata(title="", author="", word_count=100),
        chapters=[Chapter(index=1, title="c", content="x" * 100, word_count=100)],
        raw_text="",
    )
    llm = FakeLLM(return_text=_good_json())
    analyze(book, llm=llm)
    prompt = llm.last_messages[0].content
    assert "未命名" in prompt
    assert "未知" in prompt


# ---------------------------------------------------------------------------
# 长书抽样
# ---------------------------------------------------------------------------

def test_long_book_triggers_sampling():
    """字数 > 阈值时走抽样路径,prompt 含省略标记。"""
    llm = FakeLLM(return_text=_good_json())
    book = _long_book(total_words=LONG_BOOK_THRESHOLD * 2, chapters=10)
    analyze(book, llm=llm)
    prompt = llm.last_messages[0].content
    assert "[... 中间章节略 ...]" in prompt


def test_long_book_includes_last_chapter():
    """抽样应保留末章(便于 LLM 看结尾)。"""
    llm = FakeLLM(return_text=_good_json())
    book = _long_book(total_words=LONG_BOOK_THRESHOLD * 2, chapters=10)
    analyze(book, llm=llm)
    prompt = llm.last_messages[0].content
    assert "第 10 章" in prompt


def test_long_book_prompt_size_bounded():
    """抽样后 prompt 字数应被压制(给个宽松上限)。"""
    llm = FakeLLM(return_text=_good_json())
    book = _long_book(total_words=200_000, chapters=20)
    analyze(book, llm=llm)
    prompt = llm.last_messages[0].content
    # SAMPLE_WORDS_CAP 是字数,字符数大概 2x 余量 + prompt 模板 + 章节标题
    assert len(prompt) < SAMPLE_WORDS_CAP * 3, f"prompt 太大: {len(prompt)}"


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
    llm = FakeLLM(
        return_text=f"好的,以下是分析结果:\n{_good_json()}\n\n希望对你有帮助。"
    )
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "business"


# ---------------------------------------------------------------------------
# 字段校验与兜底
# ---------------------------------------------------------------------------

def test_invalid_book_type_falls_back_to_general():
    bad = json.dumps(
        {"book_type": "magic", "confidence": 0.8, "summary": "x"},
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    assert result.book_type == "general"


def test_confidence_clipped_high():
    bad = json.dumps({"book_type": "fiction", "confidence": 1.5}, ensure_ascii=False)
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    assert result.confidence == 1.0


def test_confidence_clipped_low():
    bad = json.dumps({"book_type": "fiction", "confidence": -0.3}, ensure_ascii=False)
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    assert result.confidence == 0.0


def test_confidence_invalid_type_defaults_zero():
    bad = json.dumps({"book_type": "fiction", "confidence": "high"}, ensure_ascii=False)
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    assert result.confidence == 0.0


def test_missing_optional_fields_default_empty():
    """LLM 只给最小字段,缺失列表回落空。"""
    minimal = json.dumps({"book_type": "fiction", "confidence": 0.7}, ensure_ascii=False)
    llm = FakeLLM(return_text=minimal)
    result = analyze(_short_book(), llm=llm)
    assert result.core_themes == []
    assert result.key_insights == []
    assert result.quotes == []
    assert result.key_chapters == []
    assert result.summary == ""


def test_key_chapters_filters_non_int():
    bad = json.dumps(
        {
            "book_type": "fiction",
            "confidence": 0.7,
            "key_chapters": [1, "two", 3, None, 5.0],
        },
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=bad)
    result = analyze(_short_book(), llm=llm)
    # "two" 和 None 被过滤,5.0 → 5
    assert result.key_chapters == [1, 3, 5]


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_llm_returns_non_json_raises():
    llm = FakeLLM(return_text="抱歉我不理解你的请求。")
    with pytest.raises(AnalyzerError, match="JSON"):
        analyze(_short_book(), llm=llm)


def test_llm_returns_json_array_raises():
    llm = FakeLLM(return_text='[1, 2, 3]')
    with pytest.raises(AnalyzerError, match="JSON"):
        analyze(_short_book(), llm=llm)
