"""跨层数据契约。

不允许在跨层调用中传递 dict;所有结构化数据使用本文件定义的 dataclass。
schemas 是五层 Pipeline 的"标准协议",任何字段调整需要在 systemPatterns.md
对应章节同步更新。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# ---------------------------------------------------------------------------
# 枚举类型
# ---------------------------------------------------------------------------

BookType = Literal[
    "fiction",      # 小说
    "business",     # 商业
    "science",      # 科普
    "practical",    # 工具书
    "tech",         # 技术
    "philosophy",   # 哲学
    "history",      # 历史
    "biography",    # 传记
    "general",      # 兜底
]

SkillName = Literal[
    "storyteller",
    "analyst",
    "teacher",
    "philosopher",
    "narrator",
]

Emotion = Literal["neutral", "warm", "serious", "excited", "reflective"]


# ---------------------------------------------------------------------------
# Layer 1: Parser 输出
# ---------------------------------------------------------------------------

@dataclass
class BookMetadata:
    title: str
    author: str = ""
    word_count: int = 0
    source_format: str = ""       # pdf | txt | docx | md | epub
    pub_date: str = ""            # e.g. "2019-03-01" or "2019" — extracted from file metadata
    publisher: str = ""           # publisher name if available
    author_nationality: str = ""  # e.g. "美" "英" for non-Chinese authors
    cover_image: bytes | None = None  # book cover image bytes (extracted from EPUB)


@dataclass
class Chapter:
    index: int
    title: str
    content: str
    word_count: int = 0


@dataclass
class ParsedBook:
    """Layer 1 → Layer 2"""
    metadata: BookMetadata
    chapters: list[Chapter] = field(default_factory=list)
    raw_text: str = ""


# ---------------------------------------------------------------------------
# Layer 2: Analyzer 输出
# ---------------------------------------------------------------------------

@dataclass
class BookAnalysis:
    """Layer 2 → Layer 3/4"""
    book_type: BookType
    confidence: float                          # 0.0 ~ 1.0
    core_themes: list[str] = field(default_factory=list)     # 3-5 个主旨
    key_chapters: list[int] = field(default_factory=list)
    key_insights: list[str] = field(default_factory=list)    # 5-10 条洞察
    quotes: list[str] = field(default_factory=list)          # 5-10 条金句
    summary: str = ""                          # 整本书一句话总结


# ---------------------------------------------------------------------------
# Layer 4: Script Generator 输出
# ---------------------------------------------------------------------------

@dataclass
class ScriptSection:
    id: int
    title: str
    text: str
    emotion: Emotion = "neutral"
    pause_before_ms: int = 0
    pause_after_ms: int = 800
    duration_estimate_sec: float = 0.0
    speaker: str = ""  # "" = single-host; "host_a" / "host_b" for podcast mode


@dataclass
class Script:
    """Layer 4 → Layer 5"""
    skill_used: SkillName
    duration_target_min: int
    sections: list[ScriptSection] = field(default_factory=list)
    total_words: int = 0
    estimated_duration_sec: float = 0.0


# ---------------------------------------------------------------------------
# LLM 抽象层数据类型
# ---------------------------------------------------------------------------

LLMRole = Literal["system", "user", "assistant"]


@dataclass
class LLMMessage:
    role: LLMRole
    content: str


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
