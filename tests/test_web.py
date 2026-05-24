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
            llm_api_key="", tts_api_key="dummy", no_tts=False,
        )

    req: PipelineRequest = captured["req"]
    assert req.tts_provider == "cosyvoice"
    assert req.tts_voice == "FunAudioLLM/CosyVoice2-0.5B:bella"
    assert req.llm_provider == "glm"
    assert req.skill == "teacher"
    assert req.duration_min == 45


# ---------------------------------------------------------------------------
# T7: provider / voice 联动 + cosyvoice key 校验
# ---------------------------------------------------------------------------

def test_refresh_voices_for_edge_returns_5_voices():
    """切到 edge → voice 下拉 5 项,默认 YunyangNeural。"""
    dd = web._refresh_voices("edge")
    assert isinstance(dd, gr.Dropdown)
    # gr.Dropdown 的 constructor_args 存初始化参数,这里直接看属性
    # Gradio 5.x:choices 可能是 list[(label, value)] 或 list[str],统一抽 value
    raw = dd.choices
    values = [c[1] if isinstance(c, tuple) else c for c in raw]
    assert len(values) == 5
    assert "zh-CN-YunyangNeural" in values
    assert dd.value == "zh-CN-YunyangNeural"


def test_refresh_voices_for_cosyvoice_returns_8_voices():
    """切到 cosyvoice → voice 下拉 8 项,默认 alex。"""
    dd = web._refresh_voices("cosyvoice")
    raw = dd.choices
    values = [c[1] if isinstance(c, tuple) else c for c in raw]
    assert len(values) == 8
    assert "FunAudioLLM/CosyVoice2-0.5B:alex" in values
    assert dd.value == "FunAudioLLM/CosyVoice2-0.5B:alex"


def test_generate_rejects_cosyvoice_without_key(upload_file, monkeypatch):
    """cosyvoice + 留空 key + env 无 SILICONFLOW_API_KEY → 友好错误,无调用 pipeline。"""
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)

    with patch("web.pipeline_mod.run") as m_run:
        audio, dl, sc, err = web.generate(
            file=upload_file,
            tts_provider="cosyvoice",
            tts_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=False,
        )

    assert audio is None and dl is None and sc is None
    assert "CosyVoice" in err and "SiliconFlow" in err
    m_run.assert_not_called()  # 校验失败时不该跑 pipeline


def test_generate_cosyvoice_with_ui_key_passes_through(
    upload_file, sample_book, sample_analysis, sample_script, monkeypatch
):
    """cosyvoice + UI 输入 key → 校验通过,key 透传给 PipelineRequest。"""
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)
    captured = {}

    def _spy(request):
        captured["req"] = request
        yield from _make_pipeline_run(
            sample_book, sample_analysis, sample_script
        )(request)

    with patch("web.pipeline_mod.run", side_effect=_spy):
        audio, dl, sc, err = web.generate(
            file=upload_file,
            tts_provider="cosyvoice",
            tts_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="sk-cosy-xxx", no_tts=False,
        )

    assert err == ""
    assert captured["req"].tts_api_key == "sk-cosy-xxx"


def test_generate_empty_api_keys_become_none(
    upload_file, sample_book, sample_analysis, sample_script
):
    """留空 / 仅空格 → PipelineRequest 收到 None,触发 .env 回退。"""
    captured = {}

    def _spy(request):
        captured["req"] = request
        yield from _make_pipeline_run(
            sample_book, sample_analysis, sample_script
        )(request)

    with patch("web.pipeline_mod.run", side_effect=_spy):
        web.generate(
            file=upload_file,
            tts_provider="edge",  # edge 不需 key
            tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="   ", tts_api_key="", no_tts=False,
        )

    assert captured["req"].llm_api_key is None
    assert captured["req"].tts_api_key is None


def test_generate_explicit_api_keys_pass_through(
    upload_file, sample_book, sample_analysis, sample_script
):
    """显式非空 key → 透传(不当空处理)。"""
    captured = {}

    def _spy(request):
        captured["req"] = request
        yield from _make_pipeline_run(
            sample_book, sample_analysis, sample_script
        )(request)

    with patch("web.pipeline_mod.run", side_effect=_spy):
        web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="sk-llm-yyy", tts_api_key="sk-tts-zzz", no_tts=False,
        )

    assert captured["req"].llm_api_key == "sk-llm-yyy"
    assert captured["req"].tts_api_key == "sk-tts-zzz"


# ---------------------------------------------------------------------------
# T8: gr.Progress 集成
# ---------------------------------------------------------------------------

def test_generate_progress_called_per_pipeline_event(
    upload_file, sample_book, sample_analysis, sample_script
):
    """progress 被调用 ≥ 5 次,frac 单调非降,desc 含 [N/5] 标号。"""
    from unittest.mock import Mock

    fake_run = _make_pipeline_run(sample_book, sample_analysis, sample_script)
    progress_mock = Mock()

    with patch("web.pipeline_mod.run", side_effect=fake_run):
        web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=False,
            progress=progress_mock,
        )

    # fake_run yield 5 layer × (start + done) = 10 PipelineEvent + 1 PipelineResult
    assert progress_mock.call_count >= 5

    # 收集所有调用的 frac(第一位置参数)
    fractions = [call.args[0] for call in progress_mock.call_args_list]
    assert all(0.0 < f <= 1.0 for f in fractions)
    assert fractions == sorted(fractions), f"frac 应单调非降:{fractions}"

    # 收集所有 desc(kwarg)
    descs = [call.kwargs.get("desc", "") for call in progress_mock.call_args_list]
    assert any("[1/5]" in d for d in descs)
    assert any("[5/5]" in d for d in descs)
    assert any("Parser" in d for d in descs)
    assert any("Tts" in d for d in descs)


def test_generate_progress_skipped_status_has_marker(
    upload_file, sample_book, sample_analysis, sample_script
):
    """--no-tts 时 layer 5 yield skipped → progress desc 含 '跳过'。"""
    from unittest.mock import Mock

    fake_run = _make_pipeline_run(sample_book, sample_analysis, sample_script)
    progress_mock = Mock()

    with patch("web.pipeline_mod.run", side_effect=fake_run):
        web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=True,
            progress=progress_mock,
        )

    descs = [call.kwargs.get("desc", "") for call in progress_mock.call_args_list]
    # 至少一次 desc 含"跳过"标记
    assert any("跳过" in d for d in descs), f"descs={descs}"


# ---------------------------------------------------------------------------
# T9: 错误处理(friendly red message, no traceback)
# ---------------------------------------------------------------------------

def _run_generate_with_exc(upload_file, exc, **overrides):
    """跑 generate 但 mock pipeline.run 抛指定异常,返回 4-tuple。"""
    def _raising_gen(_request):
        # 让函数变成 generator,首次推进时立刻抛
        if False:  # pragma: no cover - 仅作为 yield 标记
            yield
        raise exc

    kwargs = dict(
        tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
        llm_provider="deepseek", skill="auto", duration_min=30,
        llm_api_key="", tts_api_key="", no_tts=False,
    )
    kwargs.update(overrides)
    with patch("web.pipeline_mod.run", side_effect=_raising_gen):
        return web.generate(file=upload_file, **kwargs)


def test_generate_llm_config_error_friendly(upload_file):
    from core.llm import LLMConfigError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, LLMConfigError("missing DEEPSEEK_API_KEY")
    )
    assert audio is None and dl is None and sc is None
    assert "LLM 配置错误" in err
    assert "missing DEEPSEEK_API_KEY" in err
    assert "Traceback" not in err


def test_generate_parser_error_friendly(upload_file):
    from core.parser import ParserError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, ParserError("bad file format inside")
    )
    assert audio is None and dl is None and sc is None
    assert "解析失败" in err
    assert "bad file format inside" in err
    assert "Traceback" not in err


def test_generate_mineru_not_installed_hint(upload_file):
    """MinerUNotInstalledError → 错误含 pip install mineru 提示。"""
    from core.parser import MinerUNotInstalledError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, MinerUNotInstalledError("mineru 命令未找到")
    )
    assert audio is None and dl is None and sc is None
    assert "pip install" in err and "mineru" in err
    assert "Traceback" not in err


def test_generate_analyzer_error_friendly(upload_file):
    from core.analyzer import AnalyzerError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, AnalyzerError("无法解析 JSON 输出")
    )
    assert audio is None and dl is None and sc is None
    assert "分析失败" in err
    assert "Traceback" not in err


def test_generate_script_gen_error_friendly(upload_file):
    from core.script_gen import ScriptGenError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, ScriptGenError("LLM 返回空 sections")
    )
    assert audio is None and dl is None and sc is None
    assert "脚本生成失败" in err
    assert "Traceback" not in err


def test_generate_tts_error_without_fallback_friendly(upload_file):
    """TTS 失败 + 无 fallback 文件 → 红字 TTS 失败,不暴露 traceback。"""
    from core.tts_engine import TTSError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, TTSError("Edge-TTS 网络挂了")
    )
    assert audio is None and dl is None and sc is None
    assert "TTS 失败" in err
    assert "Traceback" not in err


def test_generate_llm_error_friendly(upload_file):
    from core.llm import LLMError
    audio, dl, sc, err = _run_generate_with_exc(
        upload_file, LLMError("rate limit exhausted")
    )
    assert audio is None and dl is None and sc is None
    assert "LLM 调用失败" in err
    assert "Traceback" not in err


# ---------------------------------------------------------------------------
# T10: --no-tts 复选框 + TTS 失败 fallback 下载
# ---------------------------------------------------------------------------

def test_generate_tts_error_with_fallback_returns_script_json(
    upload_file, sample_script
):
    """TTS 失败 + pipeline 已写 fallback `.script.json` → 返回该路径供下载。"""
    from dataclasses import asdict
    import json as _json
    from core.tts_engine import TTSError

    def _raising_with_fallback(request):
        # 模拟 pipeline.run 行为:跑完前 4 层,TTS 失败前先把 script 写到旁路
        yield from ()  # generator 标记
        # 写 fallback(模拟 core/pipeline.py 第 197-198 行)
        fallback = request.output_path.with_suffix(".script.json")
        fallback.parent.mkdir(parents=True, exist_ok=True)
        fallback.write_text(
            _json.dumps(asdict(sample_script), ensure_ascii=False),
            encoding="utf-8",
        )
        raise TTSError("CosyVoice 网络重试耗尽")

    with patch("web.pipeline_mod.run", side_effect=_raising_with_fallback):
        audio, dl, sc, err = web.generate(
            file=upload_file,
            tts_provider="cosyvoice",
            tts_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="sk-x", no_tts=False,
        )

    assert audio is None  # 无音频
    assert dl is not None
    assert Path(dl).exists() and dl.endswith(".script.json")
    assert sc is None  # 失败路径不展示 script_dict(用户下载 JSON 自己看)
    assert "TTS 失败" in err
    assert "脚本已保存" in err  # 提示有旁路下载
    assert "Traceback" not in err


def test_generate_no_tts_skips_audio_returns_script_dict(
    upload_file, sample_book, sample_analysis, sample_script
):
    """--no-tts:audio=None,file=script.json,script_dict 含 sections,无错。"""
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
    assert sc is not None and len(sc["sections"]) >= 1


def test_generate_no_tts_passes_through_to_pipeline_request(
    upload_file, sample_book, sample_analysis, sample_script
):
    """no_tts=True 应在 PipelineRequest 内为 True,触发 pipeline 内 layer 5 跳过。"""
    captured = {}

    def _spy(request):
        captured["req"] = request
        yield from _make_pipeline_run(
            sample_book, sample_analysis, sample_script
        )(request)

    with patch("web.pipeline_mod.run", side_effect=_spy):
        web.generate(
            file=upload_file,
            tts_provider="edge", tts_voice="zh-CN-YunyangNeural",
            llm_provider="deepseek", skill="auto", duration_min=30,
            llm_api_key="", tts_api_key="", no_tts=True,
        )

    assert captured["req"].no_tts is True
    # no_tts 时 output_path 后缀应是 .script.json(便于用户下载)
    assert str(captured["req"].output_path).endswith(".script.json")




