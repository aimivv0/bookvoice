"""Script Generator 单元测试。

不依赖真实 LLM。注入 mock LLM 客户端,验证:
- 5 种 skill 都能加载对应 prompt 并填入(spy prompt 内容)
- 占位符填充正确(title/author/type/summary/themes/insights/quotes/duration/target_words)
- JSON 解析:7-section 构造 Script
- 容错:code fence / 前后文本
- duration_estimate 计算(中文 280 字/分钟)
- pause_ms 范围 clip 0-2000
- emotion 枚举校验回落 neutral
- 错误:非 JSON / 缺 sections / sections 全空 / 未知 skill
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from core.schemas import (
    BookAnalysis,
    BookMetadata,
    LLMResponse,
)
from core.script_gen import (
    CHINESE_WORDS_PER_MINUTE,
    ScriptGenError,
    generate,
)


# ---------------------------------------------------------------------------
# Fake LLM
# ---------------------------------------------------------------------------

@dataclass
class FakeLLM:
    return_text: str
    last_prompt: str = ""

    def chat(self, messages, *, system=None, temperature=0.7, max_tokens=4096):
        self.last_prompt = messages[0].content
        return LLMResponse(
            text=self.return_text,
            input_tokens=100,
            output_tokens=50,
            model="fake-model",
        )


def _sample_analysis(book_type="business") -> BookAnalysis:
    return BookAnalysis(
        book_type=book_type,
        confidence=0.9,
        summary="一句话总结",
        core_themes=["主题1", "主题2"],
        key_insights=["洞察 A", "洞察 B", "洞察 C"],
        quotes=["金句 1", "金句 2"],
        key_chapters=[1, 3],
    )


def _sample_metadata(title="测试书", author="某某") -> BookMetadata:
    return BookMetadata(title=title, author=author, word_count=10000)


def _sample_sections_json(titles: tuple[str, ...]) -> str:
    """构造 7 段正常返回 JSON,标题按传入元组。"""
    return json.dumps(
        {
            "sections": [
                {
                    "id": i + 1,
                    "title": title,
                    "text": f"第 {i + 1} 段正文" + "内容" * 30,
                    "emotion": "neutral",
                    "pause_before_ms": 500,
                    "pause_after_ms": 800,
                }
                for i, title in enumerate(titles)
            ]
        },
        ensure_ascii=False,
    )


# ---------------------------------------------------------------------------
# 5 种 SKILL 加载对应 prompt
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "skill,book_type,prompt_signature",
    [
        ("storyteller", "fiction", "小说讲述人"),
        ("analyst", "business", "商业书 / 科普书"),
        ("teacher", "practical", "耐心、清楚、爱举例子的老师"),
        ("philosopher", "philosophy", "思考型的哲学讲述人"),
        ("narrator", "history", "历史 / 传记讲述人"),
    ],
)
def test_each_skill_loads_correct_prompt(skill, book_type, prompt_signature):
    """每种 skill 应加载对应 prompt(用 prompt 首行特征字符串验证)。"""
    from skills import analyst, narrator, philosopher, storyteller, teacher

    mod = {
        "storyteller": storyteller,
        "analyst": analyst,
        "teacher": teacher,
        "philosopher": philosopher,
        "narrator": narrator,
    }[skill]
    titles = mod.SECTION_TITLES

    llm = FakeLLM(return_text=_sample_sections_json(titles))
    generate(_sample_analysis(book_type), _sample_metadata(), skill, 30, llm=llm)
    assert prompt_signature in llm.last_prompt


# ---------------------------------------------------------------------------
# 占位符填充
# ---------------------------------------------------------------------------

def test_prompt_filled_with_metadata_and_analysis():
    from skills import analyst

    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    generate(
        _sample_analysis("business"),
        _sample_metadata(title="深度工作", author="Cal Newport"),
        "analyst",
        30,
        llm=llm,
    )
    p = llm.last_prompt
    assert "深度工作" in p
    assert "Cal Newport" in p
    assert "business" in p
    assert "一句话总结" in p
    assert "- 主题1" in p
    assert "- 主题2" in p
    assert "- 洞察 A" in p
    assert "- 金句 1" in p
    assert "30 分钟" in p  # duration_min
    # target_words = 30 × 280 = 8400
    assert "8400" in p


def test_empty_lists_fill_placeholder_with_fallback():
    from skills import analyst

    analysis = BookAnalysis(
        book_type="business",
        confidence=0.9,
        summary="x",
        core_themes=[],
        key_insights=[],
        quotes=[],
    )
    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    generate(analysis, _sample_metadata(), "analyst", 30, llm=llm)
    # _bullets 在空列表时返回 "(无)"
    assert "(无)" in llm.last_prompt


def test_target_words_scales_with_duration():
    from skills import analyst

    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    generate(_sample_analysis(), _sample_metadata(), "analyst", 60, llm=llm)
    assert str(60 * CHINESE_WORDS_PER_MINUTE) in llm.last_prompt


# ---------------------------------------------------------------------------
# Script 构造与 duration 估算
# ---------------------------------------------------------------------------

def test_script_has_seven_sections():
    from skills import analyst

    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert len(script.sections) == 7
    assert script.skill_used == "analyst"
    assert script.duration_target_min == 30


def test_duration_estimate_per_section():
    """每段 duration_estimate_sec = 字符数 / 280 * 60。"""
    from skills import analyst

    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    s = script.sections[0]
    # text 为 "第 1 段正文" + "内容" * 30 = (5 + 1 + 60) 字 = 66 字
    expected = round(66 / CHINESE_WORDS_PER_MINUTE * 60, 2)
    # 容差 0.5 秒(分隔空格的处理细节)
    assert abs(s.duration_estimate_sec - expected) < 0.5


def test_total_words_and_duration_sum():
    from skills import analyst

    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert script.total_words > 0
    # estimated 包括 pause
    pause_total_sec = sum(
        (s.pause_before_ms + s.pause_after_ms) / 1000 for s in script.sections
    )
    section_total_sec = sum(s.duration_estimate_sec for s in script.sections)
    assert (
        abs(script.estimated_duration_sec - (section_total_sec + pause_total_sec))
        < 0.1
    )


# ---------------------------------------------------------------------------
# JSON 容错
# ---------------------------------------------------------------------------

def test_code_fence_stripped():
    from skills import analyst

    body = _sample_sections_json(analyst.SECTION_TITLES)
    llm = FakeLLM(return_text=f"```json\n{body}\n```")
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert len(script.sections) == 7


def test_surrounding_text_stripped():
    from skills import analyst

    body = _sample_sections_json(analyst.SECTION_TITLES)
    llm = FakeLLM(return_text=f"以下是脚本:\n{body}\n\n谢谢。")
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert len(script.sections) == 7


# ---------------------------------------------------------------------------
# 字段校验
# ---------------------------------------------------------------------------

def test_invalid_emotion_falls_back_neutral():
    bad = json.dumps(
        {
            "sections": [
                {
                    "id": 1,
                    "title": "问题",
                    "text": "正文" * 20,
                    "emotion": "panic",
                    "pause_before_ms": 0,
                    "pause_after_ms": 500,
                }
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=bad)
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert script.sections[0].emotion == "neutral"


def test_pause_clipped_to_range():
    bad = json.dumps(
        {
            "sections": [
                {
                    "id": 1,
                    "title": "问题",
                    "text": "正文" * 20,
                    "emotion": "neutral",
                    "pause_before_ms": -500,
                    "pause_after_ms": 9999,
                }
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=bad)
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    s = script.sections[0]
    assert s.pause_before_ms == 0
    assert s.pause_after_ms == 2000


def test_empty_text_section_skipped():
    """空 text 段应被丢弃。"""
    payload = json.dumps(
        {
            "sections": [
                {"id": 1, "title": "问题", "text": "实质内容" * 20, "emotion": "neutral"},
                {"id": 2, "title": "论点", "text": "", "emotion": "neutral"},
                {"id": 3, "title": "框架", "text": "更多内容" * 20, "emotion": "neutral"},
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=payload)
    script = generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
    assert len(script.sections) == 2


def test_metadata_defaults_when_missing():
    from skills import analyst

    metadata = BookMetadata(title="", author="", word_count=0)
    llm = FakeLLM(return_text=_sample_sections_json(analyst.SECTION_TITLES))
    generate(_sample_analysis(), metadata, "analyst", 30, llm=llm)
    assert "未命名" in llm.last_prompt
    assert "未知" in llm.last_prompt


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_unknown_skill_raises():
    llm = FakeLLM(return_text="{}")
    with pytest.raises(ScriptGenError, match="未知 SKILL"):
        generate(_sample_analysis(), _sample_metadata(), "magician", 30, llm=llm)  # type: ignore[arg-type]


def test_non_json_response_raises():
    llm = FakeLLM(return_text="抱歉,无法生成。")
    with pytest.raises(ScriptGenError, match="JSON"):
        generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)


def test_missing_sections_key_raises():
    llm = FakeLLM(return_text='{"foo": "bar"}')
    with pytest.raises(ScriptGenError, match="sections"):
        generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)


def test_empty_sections_after_filter_raises():
    """sections 全是空 text → 过滤完为空数组 → 抛错。"""
    payload = json.dumps(
        {
            "sections": [
                {"id": 1, "title": "问题", "text": ""},
                {"id": 2, "title": "论点", "text": "  "},
            ]
        },
        ensure_ascii=False,
    )
    llm = FakeLLM(return_text=payload)
    with pytest.raises(ScriptGenError, match="空"):
        generate(_sample_analysis(), _sample_metadata(), "analyst", 30, llm=llm)
