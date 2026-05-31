"""tests/test_pipeline.py — `core.pipeline.run` generator 测试。

mock 五层入口(parse / analyze / route / script_generate / synthesize)+ LLM
构造,验证:
  - yield 事件顺序(五层 done + 最终 PipelineResult)
  - --no-tts 分支(写 JSON,跳过 synthesize)
  - 显式 skill 跳过 router,auto 调 router
  - 异常透传(ParserError / LLMConfigError / TTSError)
  - TTS 失败时先写 fallback 再 raise
  - api_key 透传到 LLM 构造与 synthesize 调用

patch 点:`core.pipeline.<name>`(pipeline 模块 namespace),不动原始模块,避免
干扰其他 test 文件(P2-TTS-1 测的就是原始模块)。
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from core.llm import LLMConfigError
from core.parser import ParserError
from core.pipeline import (
    PipelineEvent,
    PipelineRequest,
    PipelineResult,
    run,
)
from core.schemas import (
    BookAnalysis,
    BookMetadata,
    Chapter,
    ParsedBook,
    Script,
    ScriptSection,
)
from core.tts_engine import TTSError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_book():
    return ParsedBook(
        metadata=BookMetadata(title="测试书", author="某某", word_count=400),
        chapters=[Chapter(index=1, title="ch1", content="x" * 400, word_count=400)],
    )


@pytest.fixture
def sample_analysis():
    return BookAnalysis(
        book_type="business",
        confidence=0.9,
        summary="一句话",
        core_themes=["t1"],
        key_insights=["i1"],
        quotes=["q1"],
    )


@pytest.fixture
def sample_script():
    return Script(
        skill_used="analyst",
        duration_target_min=30,
        sections=[
            ScriptSection(
                id=1, title="问题", text="正文" * 50, emotion="neutral",
                pause_before_ms=0, pause_after_ms=800, duration_estimate_sec=22.0,
            ),
        ],
        total_words=100,
        estimated_duration_sec=22.0,
    )


def _make_request(tmp_path: Path, **overrides) -> PipelineRequest:
    """构造默认 PipelineRequest,可覆盖任意字段。"""
    kwargs = dict(
        input_path=tmp_path / "in.txt",
        output_path=tmp_path / "out.mp3",
        skill="auto",
        duration_min=30,
        no_tts=False,
    )
    kwargs.update(overrides)
    return PipelineRequest(**kwargs)


def _fake_synth_writes_mp3(script, output_path, **kw):
    """模拟 synthesize:在 output_path 写一个占位 mp3 字节。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(b"fake-mp3-content")
    return output_path


# ---------------------------------------------------------------------------
# 1. yield 顺序 + 终结 result
# ---------------------------------------------------------------------------

def test_run_yields_five_done_events_then_result(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """五层都 mock 成功 → yield 顺序:
       (parser start, parser done) × 1
       (analyzer start, analyzer done) × 1
       (router start, router done) × 1
       (script_gen start, script_gen done) × 1
       (tts start, tts done) × 1
       PipelineResult × 1
    """
    req = _make_request(tmp_path)
    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="analyst"), \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=_fake_synth_writes_mp3):
        items = list(run(req))

    events = [it for it in items if isinstance(it, PipelineEvent)]
    results = [it for it in items if isinstance(it, PipelineResult)]

    # 5 active layers × 2 events + notes_gen "skipped" = 11 events
    assert len(events) == 11
    assert len(results) == 1
    # 最后一个 item 必须是 PipelineResult
    assert isinstance(items[-1], PipelineResult)

    expected_order = [
        ("parser", "start"), ("parser", "done"),
        ("analyzer", "start"), ("analyzer", "done"),
        ("router", "start"), ("router", "done"),
        ("script_gen", "start"), ("script_gen", "done"),
        ("notes_gen", "skipped"),
        ("tts", "start"), ("tts", "done"),
    ]
    actual_order = [(e.layer, e.status) for e in events]
    assert actual_order == expected_order

    # PipelineResult 字段完整
    result = results[0]
    assert result.book is sample_book
    assert result.analysis is sample_analysis
    assert result.skill_used == "analyst"
    assert result.script is sample_script
    assert result.tts_skipped is False
    assert result.total_elapsed_sec >= 0


# ---------------------------------------------------------------------------
# 2. --no-tts 分支
# ---------------------------------------------------------------------------

def test_run_no_tts_skips_layer5_and_writes_json(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """no_tts=True → synthesize 不调用,output_path 是 JSON,含 sections 字段。"""
    output_path = tmp_path / "out.json"
    req = _make_request(tmp_path, output_path=output_path, no_tts=True)

    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="analyst"), \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize") as m_synth:
        items = list(run(req))

    assert m_synth.call_count == 0
    assert output_path.exists()

    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert "sections" in data
    assert isinstance(data["sections"], list)
    assert len(data["sections"]) == 1

    # 最后 PipelineResult.tts_skipped=True
    result = items[-1]
    assert isinstance(result, PipelineResult)
    assert result.tts_skipped is True

    # tts layer yield 一次 skipped(无 start/done)
    tts_events = [
        e for e in items
        if isinstance(e, PipelineEvent) and e.layer == "tts"
    ]
    assert len(tts_events) == 1
    assert tts_events[0].status == "skipped"


# ---------------------------------------------------------------------------
# 3. 显式 skill 跳过 router
# ---------------------------------------------------------------------------

def test_run_explicit_skill_skips_router_decision(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """skill='philosopher' → route 不被调用,result.skill_used=='philosopher'。"""
    req = _make_request(tmp_path, skill="philosopher")
    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route") as m_route, \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=_fake_synth_writes_mp3):
        items = list(run(req))

    assert m_route.call_count == 0
    result = items[-1]
    assert isinstance(result, PipelineResult)
    assert result.skill_used == "philosopher"


# ---------------------------------------------------------------------------
# 4. auto skill 调 router
# ---------------------------------------------------------------------------

def test_run_skill_auto_calls_router(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """skill='auto' → route 被调用一次,返回值用作 skill_used。"""
    req = _make_request(tmp_path, skill="auto")
    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="teacher") as m_route, \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=_fake_synth_writes_mp3):
        items = list(run(req))

    assert m_route.call_count == 1
    # route 收到 analysis(第一位置参数)
    assert m_route.call_args.args[0] is sample_analysis

    result = items[-1]
    assert isinstance(result, PipelineResult)
    assert result.skill_used == "teacher"


# ---------------------------------------------------------------------------
# 5. ParserError 透传
# ---------------------------------------------------------------------------

def test_run_propagates_parser_error(tmp_path):
    """parse 抛 ParserError → 透传(不被 pipeline 包装为其他类型)。"""
    req = _make_request(tmp_path)
    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", side_effect=ParserError("文件损坏")):
        with pytest.raises(ParserError, match="文件损坏"):
            list(run(req))


# ---------------------------------------------------------------------------
# 6. LLMConfigError 透传
# ---------------------------------------------------------------------------

def test_run_propagates_llm_config_error(tmp_path, sample_book):
    """LLM.__init__ 抛 LLMConfigError → 透传。

    pipeline 先跑 parser 再构造 LLM,所以 parse 要返回正常 book。
    """
    req = _make_request(tmp_path)
    with patch("core.pipeline.parse", return_value=sample_book), \
         patch(
             "core.pipeline.LLM",
             side_effect=LLMConfigError("missing DEEPSEEK_API_KEY"),
         ):
        with pytest.raises(LLMConfigError, match="DEEPSEEK_API_KEY"):
            list(run(req))


# ---------------------------------------------------------------------------
# 7. TTS 失败 → 先写 fallback,再 raise
# ---------------------------------------------------------------------------

def test_run_tts_failure_writes_fallback_then_raises(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """synthesize 抛 TTSError → `output_path.with_suffix('.script.json')` 已落盘,
    且异常透传给调用方。"""
    output_path = tmp_path / "out.mp3"
    req = _make_request(tmp_path, output_path=output_path)

    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="analyst"), \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=TTSError("Edge-TTS 网络挂了")):
        with pytest.raises(TTSError, match="网络挂了"):
            list(run(req))

    fallback = output_path.with_suffix(".script.json")
    assert fallback.exists(), f"fallback {fallback} 应在 raise 之前被写出"

    data = json.loads(fallback.read_text(encoding="utf-8"))
    assert "sections" in data
    assert len(data["sections"]) == 1


# ---------------------------------------------------------------------------
# 8. api_key 透传
# ---------------------------------------------------------------------------

def test_run_passes_api_keys_to_llm_and_tts(
    tmp_path, sample_book, sample_analysis, sample_script
):
    """request.llm_api_key='abc' → LLM(api_key='abc');
       request.tts_api_key='def' → synthesize(api_key='def')。"""
    req = _make_request(
        tmp_path, llm_api_key="abc", tts_api_key="def",
    )
    with patch("core.pipeline.LLM") as m_llm, \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="analyst"), \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=_fake_synth_writes_mp3) as m_synth:
        list(run(req))

    assert m_llm.call_count == 1
    llm_kwargs = m_llm.call_args.kwargs
    assert llm_kwargs.get("api_key") == "abc"

    assert m_synth.call_count == 1
    synth_kwargs = m_synth.call_args.kwargs
    assert synth_kwargs.get("api_key") == "def"
