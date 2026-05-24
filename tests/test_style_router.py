"""Style Router 单元测试。

无 LLM。覆盖 8 种 book_type 映射 + 低置信度兜底 + 自定义阈值。
"""
from __future__ import annotations

import pytest

from core.schemas import BookAnalysis
from core.style_router import (
    CONFIDENCE_THRESHOLD,
    DEFAULT_SKILL,
    route,
)


@pytest.mark.parametrize(
    "book_type,expected_skill",
    [
        ("fiction", "storyteller"),
        ("business", "analyst"),
        ("science", "analyst"),
        ("practical", "teacher"),
        ("tech", "teacher"),
        ("philosophy", "philosopher"),
        ("history", "narrator"),
        ("biography", "narrator"),
        ("general", "analyst"),
    ],
)
def test_book_type_maps_to_expected_skill(book_type, expected_skill):
    analysis = BookAnalysis(book_type=book_type, confidence=0.9)
    assert route(analysis) == expected_skill


def test_low_confidence_falls_back_to_default():
    analysis = BookAnalysis(book_type="philosophy", confidence=0.4)
    assert route(analysis) == DEFAULT_SKILL


def test_confidence_exactly_at_threshold_uses_mapping():
    analysis = BookAnalysis(book_type="fiction", confidence=CONFIDENCE_THRESHOLD)
    assert route(analysis) == "storyteller"


def test_confidence_just_below_threshold_uses_default():
    analysis = BookAnalysis(
        book_type="fiction", confidence=CONFIDENCE_THRESHOLD - 0.01
    )
    assert route(analysis) == DEFAULT_SKILL


def test_custom_default_skill():
    analysis = BookAnalysis(book_type="fiction", confidence=0.3)
    assert route(analysis, default_skill="teacher") == "teacher"


def test_custom_threshold():
    """提高阈值后,原本足够的置信度也会回落到默认。"""
    analysis = BookAnalysis(book_type="fiction", confidence=0.8)
    assert route(analysis, confidence_threshold=0.9) == DEFAULT_SKILL
