"""tests/test_web.py — Gradio Web Dashboard handler 测试。

不启动 server,只验 `build_ui()` 结构 + `generate(...)` handler 行为。
所有 pipeline.run 调用全 mock。
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import gradio as gr
import pytest

import web
from core.pipeline import PipelineEvent, PipelineRequest, PipelineResult
from core.schemas import (
    BookAnalysis,
    BookMetadata,
    Chapter,
    ParsedBook,
    Script,
    ScriptSection,
)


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


@pytest.fixture
def upload_file(tmp_path):
    """模拟 Gradio File 上传 — 实际就是 str 文件路径。"""
    p = tmp_path / "book.txt"
    p.write_text("一些内容" * 100, encoding="utf-8")
    return str(p)


def _make_pipeline_run(sample_book, sample_analysis, sample_script):
    """构造一个 fake pipeline.run generator,逐 yield 五层 event + 最终 PipelineResult。

    要点:成功 TTS 时 output_path 必须真的存在(用 tmp 文件代表 .mp3)。
    """
    def _fake_run(request: PipelineRequest):
        # 若 TTS 不跳过,写一个假 mp3 文件占位
        if not request.no_tts:
            request.output_path.parent.mkdir(parents=True, exist_ok=True)
            request.output_path.write_bytes(b"fake-mp3-bytes")
        else:
            # no_tts:模拟 pipeline 自己把 script JSON 写盘
            from dataclasses import asdict
            import json as _json
            request.output_path.parent.mkdir(parents=True, exist_ok=True)
            request.output_path.write_text(
                _json.dumps(asdict(sample_script), ensure_ascii=False),
                encoding="utf-8",
            )

        for layer in ("parser", "analyzer", "router", "script_gen"):
            yield PipelineEvent(layer, "start")
            yield PipelineEvent(layer, "done", elapsed_sec=0.1, detail=f"{layer} ok")

        if request.no_tts:
            yield PipelineEvent("tts", "skipped", detail="--no-tts")
        else:
            yield PipelineEvent("tts", "start")
            yield PipelineEvent("tts", "done", elapsed_sec=0.1, detail="123KB")

        skill_used = request.skill if request.skill != "auto" else "analyst"
        yield PipelineResult(
            book=sample_book,
            analysis=sample_analysis,
            skill_used=skill_used,
            script=sample_script,
            output_path=request.output_path,
            total_elapsed_sec=0.5,
            tts_skipped=request.no_tts,
        )
    return _fake_run


# ---------------------------------------------------------------------------
# T5: 骨架 smoke
# ---------------------------------------------------------------------------

def test_build_ui_returns_blocks():
    """build_ui() 应返回 gr.Blocks 实例,不真正 launch。"""
    demo = web.build_ui()
    assert isinstance(demo, gr.Blocks)


def test_supported_ext_covers_five_formats():
    assert set(web.SUPPORTED_EXT) == {".pdf", ".txt", ".md", ".markdown", ".docx"}


def test_skill_options_has_auto_plus_five_skills():
    expected = {"auto", "storyteller", "analyst", "teacher", "philosopher", "narrator"}
    assert set(web.SKILL_OPTIONS) == expected
    assert len(web.SKILL_OPTIONS) == 6


# ---------------------------------------------------------------------------
# T6: generate handler — 输入校验
# ---------------------------------------------------------------------------

def test_generate_rejects_missing_file():
    """file=None → 返回错误提示,所有结果字段为空。"""
    audio, dl, sc, err = web.generate(
        file=None,
        tts_provider="edge",
        tts_voice="zh-CN-YunyangNeural",
        llm_provider="deepseek",
        skill="auto",
        duration_min=30,
        llm_api_key="",
        tts_api_key="",
        no_tts=False,
    )
    assert audio is None and dl is None and sc is None
    assert "请先上传文件" in err


def test_generate_rejects_unsupported_format(tmp_path):
    """上传 .epub → 错误含 '暂不支持'。"""
    p = tmp_path / "book.epub"
    p.write_bytes(b"fake")
    audio, dl, sc, err = web.generate(
        file=str(p),
        tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
        llm_provider="deepseek", skill="auto", duration_min=30,
        llm_api_key="", tts_api_key="", no_tts=False,
    )
    assert audio is None and dl is None and sc is None
    assert "暂不支持" in err


def test_generate_rejects_oversized_file(tmp_path):
    """模拟 > 100MB → 错误含 '100'。"""
    p = tmp_path / "big.txt"
    p.write_bytes(b"x")
    fake_stat = p.stat()

    class FakeStat:
        st_size = 101 * 1024 * 1024

        def __getattr__(self, name):
            return getattr(fake_stat, name)

    with patch.object(Path, "stat", return_value=FakeStat()):
        audio, dl, sc, err = web.generate(
            file=str(p),
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=False,
        )
    assert audio is None and dl is None and sc is None
    assert "100" in err


# ---------------------------------------------------------------------------
# T6: generate happy paths
# ---------------------------------------------------------------------------

def test_generate_happy_path_with_tts(
    upload_file, sample_book, sample_analysis, sample_script
):
    """跑通成功路径:audio_path / file_path 都返回 mp3,script_dict 非空,无错误。"""
    fake_run = _make_pipeline_run(sample_book, sample_analysis, sample_script)
    with patch("web.pipeline_mod.run", side_effect=fake_run):
        audio, dl, sc, err = web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=False,
        )

    assert err == ""
    assert audio is not None and audio.endswith(".mp3")
    assert dl == audio
    assert sc is not None and sc["skill_used"] == "analyst"
    assert len(sc["sections"]) == 1


def test_generate_no_tts_returns_json_no_audio(
    upload_file, sample_book, sample_analysis, sample_script
):
    """--no-tts:audio=None,file=script.json,script_dict 含 sections。"""
    fake_run = _make_pipeline_run(sample_book, sample_analysis, sample_script)
    with patch("web.pipeline_mod.run", side_effect=fake_run):
        audio, dl, sc, err = web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=True,
        )

    assert err == ""
    assert audio is None
    assert dl is not None and dl.endswith(".script.json")
    assert sc is not None and sc["skill_used"] == "analyst"


def test_generate_builds_pipeline_request_from_ui_inputs(
    upload_file, sample_book, sample_analysis, sample_script
):
    """验 UI 参数正确装进 PipelineRequest(skill / duration / providers 透传)。"""
    captured = {}

    def _spy_run(request):
        captured["req"] = request
        yield from _make_pipeline_run(
            sample_book, sample_analysis, sample_script
        )(request)

    with patch("web.pipeline_mod.run", side_effect=_spy_run):
        web.generate(
            file=upload_file,
            tts_provider="cosyvoice",
            tts_voice="FunAudioLLM/CosyVoice2-0.5B:bella",
            llm_provider="glm",
            skill="teacher",
            duration_min=45,
            llm_api_key="", tts_api_key="", no_tts=False,
        )

    req: PipelineRequest = captured["req"]
    assert req.tts_provider == "cosyvoice"
    assert req.tts_voice == "FunAudioLLM/CosyVoice2-0.5B:bella"
    assert req.llm_provider == "glm"
    assert req.skill == "teacher"
    assert req.duration_min == 45
