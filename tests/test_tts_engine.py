"""TTS Engine 单元测试(T6a 重写后)。

测试范围:
- Provider 解析与 fallback(7)
- Voice 解析(3)
- Retry 行为(4)
- P1 拼接行为回归(8,全部显式 `provider="edge"` 跳过 fallback 路径)
- 错误包装(3)

Mock 策略:
- P1 拼接测试:patch `edge_tts.Communicate` 在 SDK 层,写真实最小 silent MP3,
  让 pydub 真正 from_mp3 / export(需要 ffmpeg)
- Provider 解析 / retry / 错误包装测试:patch `core.tts_engine.EdgeProvider` 或
  `core.tts_engine.CosyVoiceProvider` 在「类层」,让 `synthesize_section` 是 MagicMock,
  不真碰底层 SDK / pydub
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

from core.schemas import Script, ScriptSection


# ---------------------------------------------------------------------------
# Skip 整个文件如果 ffmpeg 缺失(pydub 必须依赖)
# ---------------------------------------------------------------------------

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="本机未装 ffmpeg,跳过 TTS 测试(pydub 需要)",
)


# ---------------------------------------------------------------------------
# 通用:确保测试不被外部环境污染(SILICONFLOW_API_KEY / BOOKVOICE_TTS_PROVIDER)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)
    monkeypatch.delenv("SILICONFLOW_BASE_URL", raising=False)
    monkeypatch.delenv("BOOKVOICE_TTS_PROVIDER", raising=False)
    yield


# ---------------------------------------------------------------------------
# Fake edge_tts.Communicate:写一段最小 silent MP3 到目标路径(P1 风格)
# ---------------------------------------------------------------------------

_FAKE_COMMUNICATE_RECORD: list[tuple[str, str, str]] = []


class _FakeCommunicate:
    """记录调用参数 + 写一段 50ms 静音 MP3 占位。"""

    def __init__(self, text: str, voice: str):
        self._text = text
        self._voice = voice

    async def save(self, file_path: str) -> None:
        from pydub import AudioSegment

        AudioSegment.silent(duration=50).export(file_path, format="mp3")
        _FAKE_COMMUNICATE_RECORD.append((self._text, self._voice, file_path))


@pytest.fixture(autouse=True)
def _reset_record():
    _FAKE_COMMUNICATE_RECORD.clear()
    yield
    _FAKE_COMMUNICATE_RECORD.clear()


@pytest.fixture
def fake_edge_tts(monkeypatch):
    import edge_tts

    monkeypatch.setattr(edge_tts, "Communicate", _FakeCommunicate)


# ---------------------------------------------------------------------------
# 辅助:构造段 / 脚本 / 写一段最小 silent MP3 到给定路径
# ---------------------------------------------------------------------------

def _section(
    id_: int,
    text: str,
    title: str = "x",
    pause_before_ms: int = 0,
    pause_after_ms: int = 500,
) -> ScriptSection:
    return ScriptSection(
        id=id_,
        title=title,
        text=text,
        emotion="neutral",
        pause_before_ms=pause_before_ms,
        pause_after_ms=pause_after_ms,
        duration_estimate_sec=1.0,
    )


def _script(sections: list[ScriptSection]) -> Script:
    return Script(
        skill_used="analyst",
        duration_target_min=3,
        sections=sections,
        total_words=sum(len(s.text) for s in sections),
        estimated_duration_sec=10.0,
    )


def _write_silent_mp3(path: Path | str, ms: int = 50) -> None:
    from pydub import AudioSegment

    AudioSegment.silent(duration=ms).export(str(path), format="mp3")


def _make_fake_provider(name: str, writer=_write_silent_mp3):
    """构造一个假 Provider 实例,`synthesize_section(text, voice, output_file)` 默认
    写一个 silent MP3 + 记录调用。需要让 SDK 异常时,改写返回的 `.synthesize_section.side_effect`。
    """
    inst = MagicMock(name=f"FakeProvider_{name}")
    inst.name = name

    def _default(text, voice, output_file):
        if writer is not None:
            writer(output_file)

    inst.synthesize_section.side_effect = _default
    return inst


def _openai_rate_limit_error(msg: str = "rate limit") -> Exception:
    from openai import RateLimitError

    resp = httpx.Response(429, request=httpx.Request("POST", "https://x"))
    return RateLimitError(msg, response=resp, body=None)


def _openai_auth_error(msg: str = "invalid api key") -> Exception:
    from openai import AuthenticationError

    resp = httpx.Response(401, request=httpx.Request("POST", "https://x"))
    return AuthenticationError(msg, response=resp, body=None)


def _openai_bad_request_error(msg: str = "bad voice") -> Exception:
    from openai import BadRequestError

    resp = httpx.Response(400, request=httpx.Request("POST", "https://x"))
    return BadRequestError(msg, response=resp, body=None)


# ===========================================================================
# 1) Provider 解析与 fallback(7 测试,EARS A 类)
# ===========================================================================

def test_default_with_key_uses_cosyvoice(tmp_path, monkeypatch):
    """默认 + 有 SILICONFLOW_API_KEY → 走 cosyvoice(CosyVoiceProvider 被构造)。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine

    fake = _make_fake_provider("cosyvoice")
    with patch.object(
        tts_engine, "CosyVoiceProvider", return_value=fake
    ) as cosy_cls, patch.object(tts_engine, "EdgeProvider") as edge_cls:
        tts_engine.synthesize(
            _script([_section(1, "你好")]),
            tmp_path / "out.mp3",
        )

    cosy_cls.assert_called_once()
    edge_cls.assert_not_called()
    # voice 默认应当是 cosyvoice 的默认
    args, kwargs = fake.synthesize_section.call_args
    assert kwargs.get("voice", args[1] if len(args) > 1 else None) or args[1]


def test_default_without_key_falls_back_to_edge(tmp_path, capsys, fake_edge_tts):
    """默认 + 无 key → fallback edge + stderr 含 warning 关键字。"""
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "你好")]), out)
    assert out.exists()

    err = capsys.readouterr().err
    assert "fallback" in err.lower() or "edge" in err
    assert "SILICONFLOW_API_KEY" in err


def test_explicit_cosyvoice_without_key_raises(tmp_path):
    """显式 provider="cosyvoice" + 无 key → TTSConfigError 含 'SILICONFLOW_API_KEY'。"""
    from core.tts_engine import TTSConfigError, synthesize

    with pytest.raises(TTSConfigError, match="SILICONFLOW_API_KEY"):
        synthesize(
            _script([_section(1, "x")]),
            tmp_path / "out.mp3",
            provider="cosyvoice",
        )


def test_explicit_edge_ignores_siliconflow_key(tmp_path, monkeypatch, fake_edge_tts):
    """显式 provider="edge" → 强制 edge,即使有 SILICONFLOW_API_KEY 也不切到 cosyvoice。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-should-be-ignored")

    from core import tts_engine

    with patch.object(tts_engine, "CosyVoiceProvider") as cosy_cls:
        tts_engine.synthesize(
            _script([_section(1, "你好")]),
            tmp_path / "out.mp3",
            provider="edge",
        )

    cosy_cls.assert_not_called()
    assert _FAKE_COMMUNICATE_RECORD  # 走了 edge 真实路径


def test_env_provider_edge_takes_effect(tmp_path, monkeypatch, fake_edge_tts):
    """env BOOKVOICE_TTS_PROVIDER=edge → 走 edge(无需 CLI 参数)。"""
    monkeypatch.setenv("BOOKVOICE_TTS_PROVIDER", "edge")

    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "x")]), out)
    assert out.exists()
    assert _FAKE_COMMUNICATE_RECORD


def test_param_overrides_env(tmp_path, monkeypatch, fake_edge_tts):
    """参数 provider="edge" 优先于 env=cosyvoice(避免无 key 时报错)。"""
    monkeypatch.setenv("BOOKVOICE_TTS_PROVIDER", "cosyvoice")
    # 没设 SILICONFLOW_API_KEY,如果走 env(cosyvoice 显式)会抛 TTSConfigError

    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(
        _script([_section(1, "x")]),
        out,
        provider="edge",
    )
    assert out.exists()
    assert _FAKE_COMMUNICATE_RECORD


def test_unknown_provider_raises(tmp_path):
    """未知 provider 名 → TTSConfigError 列出支持的 provider。"""
    from core.tts_engine import TTSConfigError, synthesize

    with pytest.raises(TTSConfigError) as exc_info:
        synthesize(
            _script([_section(1, "x")]),
            tmp_path / "out.mp3",
            provider="foo",
        )
    msg = str(exc_info.value)
    assert "foo" in msg
    assert "cosyvoice" in msg
    assert "edge" in msg


# ===========================================================================
# 2) Voice 解析(3 测试,EARS C 类)
# ===========================================================================

def test_voice_default_when_not_provided(tmp_path, fake_edge_tts):
    """voice=None → provider 默认 voice 被传到 synthesize_section。"""
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "x")]), out, provider="edge")
    assert _FAKE_COMMUNICATE_RECORD
    _, voice, _ = _FAKE_COMMUNICATE_RECORD[0]
    assert voice == "zh-CN-YunyangNeural"


def test_voice_explicit_passthrough(tmp_path, fake_edge_tts):
    """voice="xxx" → 原样透传给底层。"""
    from core.tts_engine import synthesize

    synthesize(
        _script([_section(1, "x")]),
        tmp_path / "out.mp3",
        provider="edge",
        voice="zh-CN-YunxiNeural",
    )
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunxiNeural"


def test_voice_no_cross_provider_translation(tmp_path, monkeypatch):
    """voice='zh-CN-XXX' + provider='cosyvoice' → 不翻译,让底层抛错,业务包装 TTSError 含段号 + provider 名。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine
    from core.tts_engine import TTSError

    fake = _make_fake_provider("cosyvoice")
    fake.synthesize_section.side_effect = _openai_bad_request_error("voice not supported")

    with patch.object(tts_engine, "CosyVoiceProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x", title="开场")]),
                tmp_path / "out.mp3",
                provider="cosyvoice",
                voice="zh-CN-YunyangNeural",
            )
    msg = str(exc_info.value)
    assert "第 1 段" in msg
    assert "provider=cosyvoice" in msg


# ===========================================================================
# 3) Retry(4 测试,EARS D 类)
# ===========================================================================

def test_cosyvoice_transient_error_retries_then_succeeds(tmp_path, monkeypatch):
    """cosyvoice RateLimitError × 2 后第 3 次成功 → 不抛,call_count == 3。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine

    fake = _make_fake_provider("cosyvoice")
    call_history = []

    def _flaky(text, voice, output_file):
        call_history.append((text, voice, str(output_file)))
        if len(call_history) < 3:
            raise _openai_rate_limit_error()
        _write_silent_mp3(output_file)

    fake.synthesize_section.side_effect = _flaky

    with patch.object(tts_engine, "CosyVoiceProvider", return_value=fake):
        tts_engine.synthesize(
            _script([_section(1, "x")]),
            tmp_path / "out.mp3",
            provider="cosyvoice",
        )
    assert len(call_history) == 3


def test_cosyvoice_retries_exhausted_raises_ttserror(tmp_path, monkeypatch):
    """cosyvoice RateLimitError × 3 → TTSError 含 '段' + 'provider=cosyvoice'。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine
    from core.tts_engine import TTSError

    fake = _make_fake_provider("cosyvoice")
    fake.synthesize_section.side_effect = _openai_rate_limit_error()

    with patch.object(tts_engine, "CosyVoiceProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x", title="开场")]),
                tmp_path / "out.mp3",
                provider="cosyvoice",
            )
    msg = str(exc_info.value)
    assert "段" in msg
    assert "provider=cosyvoice" in msg
    # call_count 应该等于 max_retries(默认 3)
    assert fake.synthesize_section.call_count == 3


def test_cosyvoice_non_transient_error_no_retry(tmp_path, monkeypatch):
    """cosyvoice AuthenticationError → 立即抛 TTSError,call_count == 1(非瞬时不重试)。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine
    from core.tts_engine import TTSError

    fake = _make_fake_provider("cosyvoice")
    fake.synthesize_section.side_effect = _openai_auth_error()

    with patch.object(tts_engine, "CosyVoiceProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x")]),
                tmp_path / "out.mp3",
                provider="cosyvoice",
            )
    assert "provider=cosyvoice" in str(exc_info.value)
    assert fake.synthesize_section.call_count == 1


def test_edge_transient_error_retries(tmp_path):
    """edge TimeoutError × 1 后成功 → 不抛,call_count == 2。"""
    from core import tts_engine

    fake = _make_fake_provider("edge")
    call_count = {"n": 0}

    def _flaky(text, voice, output_file):
        call_count["n"] += 1
        if call_count["n"] < 2:
            raise TimeoutError("network slow")
        _write_silent_mp3(output_file)

    fake.synthesize_section.side_effect = _flaky

    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        tts_engine.synthesize(
            _script([_section(1, "x")]),
            tmp_path / "out.mp3",
            provider="edge",
        )
    assert call_count["n"] == 2


# ===========================================================================
# 4) P1 拼接行为回归(8 测试,显式 provider="edge" 跳过 fallback)
# ===========================================================================

def test_synthesize_single_section(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    script = _script([_section(1, "你好世界")])
    result = synthesize(script, out, provider="edge")
    assert result == out
    assert out.exists()
    assert out.stat().st_size > 0
    assert len(_FAKE_COMMUNICATE_RECORD) == 1
    text, voice, _ = _FAKE_COMMUNICATE_RECORD[0]
    assert text == "你好世界"
    assert voice == "zh-CN-YunyangNeural"


def test_synthesize_multiple_sections(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    sections = [
        _section(1, "第一段文本"),
        _section(2, "第二段文本"),
        _section(3, "第三段文本"),
    ]
    synthesize(_script(sections), out, provider="edge")
    assert out.exists()
    assert len(_FAKE_COMMUNICATE_RECORD) == 3
    texts = [r[0] for r in _FAKE_COMMUNICATE_RECORD]
    assert texts == ["第一段文本", "第二段文本", "第三段文本"]


def test_voice_override(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(
        _script([_section(1, "测试")]),
        out,
        provider="edge",
        voice="zh-CN-YunxiNeural",
    )
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunxiNeural"


def test_output_parent_dir_created(tmp_path, fake_edge_tts):
    """父目录不存在时应自动创建。"""
    from core.tts_engine import synthesize

    out = tmp_path / "deep" / "nested" / "dir" / "out.mp3"
    synthesize(_script([_section(1, "x")]), out, provider="edge")
    assert out.exists()


def test_pause_affects_total_duration(tmp_path, fake_edge_tts):
    """加大 pause_after_ms 应让最终 MP3 时长变长。"""
    from pydub import AudioSegment

    from core.tts_engine import synthesize

    short = tmp_path / "short.mp3"
    synthesize(_script([_section(1, "x", pause_after_ms=0)]), short, provider="edge")
    short_dur = len(AudioSegment.from_mp3(str(short)))

    long_ = tmp_path / "long.mp3"
    synthesize(_script([_section(1, "x", pause_after_ms=2000)]), long_, provider="edge")
    long_dur = len(AudioSegment.from_mp3(str(long_)))

    assert long_dur - short_dur > 1500
    assert long_dur - short_dur < 2500


def test_pause_before_and_after_both_applied(tmp_path, fake_edge_tts):
    """pause_before_ms + pause_after_ms 都应该计入总时长。"""
    from pydub import AudioSegment

    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(
        _script([_section(1, "x", pause_before_ms=1000, pause_after_ms=1000)]),
        out,
        provider="edge",
    )
    total = len(AudioSegment.from_mp3(str(out)))
    assert total > 1900
    assert total < 2300


def test_empty_sections_raises(tmp_path, fake_edge_tts):
    from core.tts_engine import TTSError, synthesize

    with pytest.raises(TTSError, match="为空"):
        synthesize(_script([]), tmp_path / "out.mp3", provider="edge")


def test_section_synthesis_failure_wrapped(tmp_path, monkeypatch):
    """P1 测试:单段合成抛错应被包装成 TTSError,并指明哪一段。"""
    import edge_tts
    from pydub import AudioSegment

    from core.tts_engine import TTSError, synthesize

    class SelectiveBoomCommunicate:
        def __init__(self, text, voice):
            self._text = text

        async def save(self, file_path):
            if self._text == "坏文本":
                raise RuntimeError("network down")
            AudioSegment.silent(duration=50).export(file_path, format="mp3")

    monkeypatch.setattr(edge_tts, "Communicate", SelectiveBoomCommunicate)

    with pytest.raises(TTSError, match=r"第 2 段"):
        synthesize(
            _script([_section(1, "好文本"), _section(2, "坏文本", title="坏段")]),
            tmp_path / "out.mp3",
            provider="edge",
        )


# ===========================================================================
# 5) 错误包装(3 测试)
# ===========================================================================

def test_edge_exception_wrapped_with_provider_name(tmp_path):
    """edge 异常包装 TTSError 含 provider=edge + 段号。"""
    from core import tts_engine
    from core.tts_engine import TTSError

    fake = _make_fake_provider("edge")
    fake.synthesize_section.side_effect = RuntimeError("edge_tts crashed")

    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x", title="开场"), _section(2, "y")]),
                tmp_path / "out.mp3",
                provider="edge",
            )
    msg = str(exc_info.value)
    assert "第 1 段" in msg
    assert "provider=edge" in msg
    assert "edge_tts crashed" in msg


def test_cosyvoice_exception_wrapped_with_provider_name(tmp_path, monkeypatch):
    """cosyvoice 非瞬时异常包装 TTSError 含 provider=cosyvoice + 段号 + title。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-test")

    from core import tts_engine
    from core.tts_engine import TTSError

    fake = _make_fake_provider("cosyvoice")
    fake.synthesize_section.side_effect = _openai_auth_error("bad key")

    with patch.object(tts_engine, "CosyVoiceProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x", title="第一段标题")]),
                tmp_path / "out.mp3",
                provider="cosyvoice",
            )
    msg = str(exc_info.value)
    assert "第 1 段" in msg
    assert "provider=cosyvoice" in msg
    assert "第一段标题" in msg


def test_ffmpeg_missing_wrapped(tmp_path):
    """pydub 报 FileNotFoundError(找不到 ffmpeg) → FFmpegNotFoundError。"""
    from core import tts_engine
    from core.tts_engine import FFmpegNotFoundError

    fake = _make_fake_provider("edge")

    def _no_ffmpeg(text, voice, output_file):
        # 模拟 pydub 调 ffmpeg 时 FileNotFoundError(由 subprocess 抛)
        raise FileNotFoundError(2, "ffmpeg not found")

    fake.synthesize_section.side_effect = _no_ffmpeg

    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        with pytest.raises(FFmpegNotFoundError, match="ffmpeg"):
            tts_engine.synthesize(
                _script([_section(1, "x")]),
                tmp_path / "out.mp3",
                provider="edge",
            )
