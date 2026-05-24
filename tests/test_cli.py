"""CLI 端到端测试。

用 click.testing.CliRunner mock 各 Layer 入口,验证 CLI 串联正确性。
不打 LLM / TTS 真实网络。
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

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
def runner():
    return CliRunner()


@pytest.fixture
def input_txt(tmp_path):
    p = tmp_path / "book.txt"
    p.write_text(
        "# 测试书\n\n第一章 引言\n\n这是测试内容。" * 20,
        encoding="utf-8",
    )
    return p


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
            ScriptSection(id=1, title="问题", text="正文" * 50, emotion="neutral",
                          pause_before_ms=0, pause_after_ms=800, duration_estimate_sec=22.0),
        ],
        total_words=100,
        estimated_duration_sec=22.0,
    )


@pytest.fixture
def all_layers_mocked(sample_book, sample_analysis, sample_script):
    """patch 五层入口 + LLM 构造,确保不打网络。

    T4 重构后:cli.py 走 `core.pipeline.run`,五层入口在 pipeline 模块的命名空间里
    (pipeline.py 用 `from core.parser import parse` 等 import 进来)。patch 这些
    pipeline 内部符号即可让真实 `pipeline.run` 跑通而五层全被替身。
    """
    with patch("core.pipeline.LLM") as m_llm, \
         patch("core.pipeline.parse", return_value=sample_book) as m_parse, \
         patch("core.pipeline.analyze", return_value=sample_analysis) as m_analyze, \
         patch("core.pipeline.route", return_value="analyst") as m_route, \
         patch("core.pipeline.script_generate", return_value=sample_script) as m_script, \
         patch("core.pipeline.synthesize") as m_synth:

        # 让 synthesize 在 output_path 写个假 mp3
        def _fake_synth(script, output_path, **kw):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"fake-mp3-content")
            return output_path

        m_synth.side_effect = _fake_synth

        yield {
            "LLM": m_llm,
            "parse": m_parse,
            "analyze": m_analyze,
            "route": m_route,
            "script_generate": m_script,
            "synthesize": m_synth,
        }


# ---------------------------------------------------------------------------
# 基本
# ---------------------------------------------------------------------------

def test_help_works(runner):
    from cli import main
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "BookVoice" in result.output
    assert "--input" in result.output
    assert "--no-tts" in result.output


def test_missing_input_errors(runner, tmp_path):
    from cli import main
    result = runner.invoke(main, ["-o", str(tmp_path / "out.mp3")])
    assert result.exit_code != 0
    assert "input" in result.output.lower() or "required" in result.output.lower()


def test_nonexistent_input_errors(runner, tmp_path):
    from cli import main
    result = runner.invoke(
        main, ["-i", str(tmp_path / "ghost.pdf"), "-o", str(tmp_path / "out.mp3")]
    )
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_happy_path_invokes_all_layers(runner, input_txt, tmp_path, all_layers_mocked):
    """跑完整 CLI,验证五层都被调用,MP3 落盘。"""
    from cli import main
    out = tmp_path / "out.mp3"
    result = runner.invoke(main, ["-i", str(input_txt), "-o", str(out)])

    assert result.exit_code == 0, f"exit={result.exit_code}, output:\n{result.output}"
    assert out.exists() and out.stat().st_size > 0
    # 五层都被调用一次
    all_layers_mocked["parse"].assert_called_once()
    all_layers_mocked["analyze"].assert_called_once()
    all_layers_mocked["route"].assert_called_once()
    all_layers_mocked["script_generate"].assert_called_once()
    all_layers_mocked["synthesize"].assert_called_once()


def test_explicit_skill_skips_router(runner, input_txt, tmp_path, all_layers_mocked):
    """--skill 显式指定时,router.route() 不该被调(但 script_gen 收到该 skill)。"""
    from cli import main
    result = runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"), "--skill", "teacher"],
    )
    assert result.exit_code == 0
    all_layers_mocked["route"].assert_not_called()
    # script_generate 被传 skill="teacher"
    args, kwargs = all_layers_mocked["script_generate"].call_args
    # args 是 (analysis, metadata, skill, duration), kwargs 有 llm=
    assert "teacher" in args


def test_duration_passed_through(runner, input_txt, tmp_path, all_layers_mocked):
    from cli import main
    runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"), "--duration", "45"],
    )
    args, _ = all_layers_mocked["script_generate"].call_args
    assert 45 in args  # duration_min 位置


def test_voice_passed_to_tts(runner, input_txt, tmp_path, all_layers_mocked):
    from cli import main
    runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"),
         "--voice", "zh-CN-XiaoxiaoNeural"],
    )
    _, kwargs = all_layers_mocked["synthesize"].call_args
    assert kwargs.get("voice") == "zh-CN-XiaoxiaoNeural"


def test_provider_override(runner, input_txt, tmp_path, all_layers_mocked, monkeypatch):
    """显式 --provider 应覆盖环境变量。"""
    monkeypatch.setenv("BOOKVOICE_LLM_PROVIDER", "glm")
    from cli import main
    runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"),
         "--provider", "deepseek"],
    )
    _, kwargs = all_layers_mocked["LLM"].call_args
    assert kwargs.get("provider") == "deepseek"


# ---------------------------------------------------------------------------
# --tts-provider
# ---------------------------------------------------------------------------

def test_tts_provider_edge_passed_through(runner, input_txt, tmp_path, all_layers_mocked):
    """--tts-provider edge 应作为 provider= 传给 synthesize。"""
    from cli import main
    result = runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"),
         "--tts-provider", "edge"],
    )
    assert result.exit_code == 0, f"output:\n{result.output}"
    _, kwargs = all_layers_mocked["synthesize"].call_args
    assert kwargs.get("provider") == "edge"


def test_tts_provider_cosyvoice_passed_through(runner, input_txt, tmp_path, all_layers_mocked):
    """--tts-provider cosyvoice 应作为 provider= 传给 synthesize。"""
    from cli import main
    result = runner.invoke(
        main,
        ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3"),
         "--tts-provider", "cosyvoice"],
    )
    assert result.exit_code == 0, f"output:\n{result.output}"
    _, kwargs = all_layers_mocked["synthesize"].call_args
    assert kwargs.get("provider") == "cosyvoice"


def test_help_includes_tts_provider_option(runner):
    """--help 输出应展示 --tts-provider 及其两个枚举值。"""
    from cli import main
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "--tts-provider" in result.output
    assert "cosyvoice" in result.output
    assert "edge" in result.output


# ---------------------------------------------------------------------------
# --no-tts
# ---------------------------------------------------------------------------

def test_no_tts_writes_script_json(runner, input_txt, tmp_path, all_layers_mocked):
    """--no-tts 模式应跳过 TTS,把 Script 写成 JSON。"""
    from cli import main
    out = tmp_path / "script.json"
    result = runner.invoke(
        main, ["-i", str(input_txt), "-o", str(out), "--no-tts"]
    )
    assert result.exit_code == 0
    all_layers_mocked["synthesize"].assert_not_called()
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["skill_used"] == "analyst"
    assert len(data["sections"]) == 1
    assert data["sections"][0]["title"] == "问题"


# ---------------------------------------------------------------------------
# 错误处理
# ---------------------------------------------------------------------------

def test_llm_config_error_friendly(runner, input_txt, tmp_path):
    """缺 API key 应给出友好错误,而非 traceback。"""
    from cli import main
    with patch("core.pipeline.LLM") as m_llm:
        from core.llm import LLMConfigError
        m_llm.side_effect = LLMConfigError("Missing API key for provider 'deepseek'")
        result = runner.invoke(
            main, ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3")]
        )
    assert result.exit_code != 0
    assert "LLM 配置错误" in result.output or "Missing API key" in result.output


def test_tts_failure_saves_script(
    runner, input_txt, tmp_path, sample_book, sample_analysis, sample_script
):
    """TTS 失败时,脚本应被保存到 .script.json,方便用户后续单独合成。"""
    from cli import main
    from core.tts_engine import TTSError

    out = tmp_path / "out.mp3"
    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", return_value=sample_book), \
         patch("core.pipeline.analyze", return_value=sample_analysis), \
         patch("core.pipeline.route", return_value="analyst"), \
         patch("core.pipeline.script_generate", return_value=sample_script), \
         patch("core.pipeline.synthesize", side_effect=TTSError("Edge-TTS 网络挂了")):
        result = runner.invoke(main, ["-i", str(input_txt), "-o", str(out)])

    assert result.exit_code != 0
    fallback = out.with_suffix(".script.json")
    assert fallback.exists(), "TTS 失败时应保存 script 旁路文件"
    data = json.loads(fallback.read_text(encoding="utf-8"))
    assert data["skill_used"] == "analyst"


def test_parser_error_friendly(runner, input_txt, tmp_path):
    """Parser 错误也应给友好错误。"""
    from cli import main
    from core.parser import ParserError

    with patch("core.pipeline.LLM"), \
         patch("core.pipeline.parse", side_effect=ParserError("文件损坏")):
        result = runner.invoke(
            main, ["-i", str(input_txt), "-o", str(tmp_path / "out.mp3")]
        )
    assert result.exit_code != 0
    assert "解析失败" in result.output or "文件损坏" in result.output
