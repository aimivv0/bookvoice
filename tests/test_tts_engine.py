"""TTS Engine 单元测试。

测试范围:
- Provider 解析（只有 edge）
- Voice 解析
- Retry 行为
- P1 拼接行为回归
- 错误包装
"""
from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.schemas import Script, ScriptSection

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="本机未装 ffmpeg，跳过 TTS 测试（pydub 需要）",
)


# ---------------------------------------------------------------------------
# 环境清理
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("BOOKVOICE_TTS_PROVIDER", raising=False)
    yield


# ---------------------------------------------------------------------------
# Fake edge_tts.Communicate
# ---------------------------------------------------------------------------

_FAKE_COMMUNICATE_RECORD: list[tuple[str, str, str]] = []


class _FakeCommunicate:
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
# 辅助
# ---------------------------------------------------------------------------

def _section(id_: int, text: str, title: str = "x", pause_before_ms: int = 0, pause_after_ms: int = 500) -> ScriptSection:
    return ScriptSection(id=id_, title=title, text=text, emotion="neutral",
                         pause_before_ms=pause_before_ms, pause_after_ms=pause_after_ms,
                         duration_estimate_sec=1.0)


def _script(sections: list[ScriptSection]) -> Script:
    return Script(skill_used="analyst", duration_target_min=3, sections=sections,
                  total_words=sum(len(s.text) for s in sections), estimated_duration_sec=10.0)


def _write_silent_mp3(path: Path | str, ms: int = 50) -> None:
    from pydub import AudioSegment
    AudioSegment.silent(duration=ms).export(str(path), format="mp3")


def _make_fake_provider(name: str):
    inst = MagicMock(name=f"FakeProvider_{name}")
    inst.name = name

    def _default(text, voice, output_file):
        _write_silent_mp3(output_file)

    inst.synthesize_section.side_effect = _default
    return inst


# ===========================================================================
# 1) Provider 解析
# ===========================================================================

def test_default_uses_edge(tmp_path, fake_edge_tts):
    """默认 provider 是 edge。"""
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "你好")]), out)
    assert out.exists()
    assert _FAKE_COMMUNICATE_RECORD


def test_explicit_edge_works(tmp_path, fake_edge_tts):
    """显式 provider='edge' 正常合成。"""
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "你好")]), out, provider="edge")
    assert out.exists()


def test_unknown_provider_raises(tmp_path):
    from core.tts_engine import TTSConfigError, synthesize
    with pytest.raises(TTSConfigError) as exc_info:
        synthesize(_script([_section(1, "x")]), tmp_path / "out.mp3", provider="foo")
    assert "foo" in str(exc_info.value)
    assert "edge" in str(exc_info.value)


def test_env_provider_edge_takes_effect(tmp_path, monkeypatch, fake_edge_tts):
    monkeypatch.setenv("BOOKVOICE_TTS_PROVIDER", "edge")
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "x")]), out)
    assert out.exists()


# ===========================================================================
# 2) Voice 解析
# ===========================================================================

def test_voice_default_when_not_provided(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    synthesize(_script([_section(1, "x")]), tmp_path / "out.mp3", provider="edge")
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunyangNeural"


def test_voice_explicit_passthrough(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    synthesize(_script([_section(1, "x")]), tmp_path / "out.mp3",
               provider="edge", voice="zh-CN-YunxiNeural")
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunxiNeural"


# ===========================================================================
# 3) Retry 行为
# ===========================================================================

def test_edge_transient_error_retries(tmp_path):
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
        tts_engine.synthesize(_script([_section(1, "x")]), tmp_path / "out.mp3", provider="edge")
    assert call_count["n"] == 2


def test_retries_exhausted_raises_ttserror(tmp_path):
    from core import tts_engine
    from core.tts_engine import TTSError
    fake = _make_fake_provider("edge")
    fake.synthesize_section.side_effect = TimeoutError("always fail")
    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(
                _script([_section(1, "x", title="开场")]),
                tmp_path / "out.mp3",
                provider="edge",
                max_retries=3,
            )
    assert "第 1 段" in str(exc_info.value)


# ===========================================================================
# 4) P1 拼接行为回归
# ===========================================================================

def test_synthesize_single_section(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    result = synthesize(_script([_section(1, "你好世界")]), out, provider="edge")
    assert result == out
    assert out.exists()
    assert len(_FAKE_COMMUNICATE_RECORD) == 1
    text, voice, _ = _FAKE_COMMUNICATE_RECORD[0]
    assert text == "你好世界"
    assert voice == "zh-CN-YunyangNeural"


def test_synthesize_multiple_sections(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    sections = [_section(1, "第一段"), _section(2, "第二段"), _section(3, "第三段")]
    synthesize(_script(sections), out, provider="edge")
    assert out.exists()
    assert len(_FAKE_COMMUNICATE_RECORD) == 3
    assert [r[0] for r in _FAKE_COMMUNICATE_RECORD] == ["第一段", "第二段", "第三段"]


def test_voice_override(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    synthesize(_script([_section(1, "测试")]), tmp_path / "out.mp3",
               provider="edge", voice="zh-CN-YunxiNeural")
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunxiNeural"


def test_output_parent_dir_created(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize
    out = tmp_path / "deep" / "nested" / "out.mp3"
    synthesize(_script([_section(1, "x")]), out, provider="edge")
    assert out.exists()


def test_pause_affects_total_duration(tmp_path, fake_edge_tts):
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
    from pydub import AudioSegment
    from core.tts_engine import synthesize
    out = tmp_path / "out.mp3"
    synthesize(_script([_section(1, "x", pause_before_ms=1000, pause_after_ms=1000)]),
               out, provider="edge")
    total = len(AudioSegment.from_mp3(str(out)))
    assert 1900 < total < 2300


def test_empty_sections_raises(tmp_path, fake_edge_tts):
    from core.tts_engine import TTSError, synthesize
    with pytest.raises(TTSError, match="为空"):
        synthesize(_script([]), tmp_path / "out.mp3", provider="edge")


def test_section_synthesis_failure_wrapped(tmp_path, monkeypatch):
    import edge_tts
    from pydub import AudioSegment
    from core.tts_engine import TTSError, synthesize

    class SelectiveBoom:
        def __init__(self, text, voice):
            self._text = text

        async def save(self, file_path):
            if self._text == "坏文本":
                raise RuntimeError("network down")
            AudioSegment.silent(duration=50).export(file_path, format="mp3")

    monkeypatch.setattr(edge_tts, "Communicate", SelectiveBoom)
    with pytest.raises(TTSError, match=r"第 2 段"):
        synthesize(_script([_section(1, "好文本"), _section(2, "坏文本")]),
                   tmp_path / "out.mp3", provider="edge")


# ===========================================================================
# 5) 错误包装
# ===========================================================================

def test_edge_exception_wrapped_with_segment_info(tmp_path):
    from core import tts_engine
    from core.tts_engine import TTSError
    fake = _make_fake_provider("edge")
    fake.synthesize_section.side_effect = RuntimeError("edge_tts crashed")
    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        with pytest.raises(TTSError) as exc_info:
            tts_engine.synthesize(_script([_section(1, "x", title="开场")]),
                                  tmp_path / "out.mp3", provider="edge")
    msg = str(exc_info.value)
    assert "第 1 段" in msg
    assert "edge_tts crashed" in msg


def test_ffmpeg_missing_wrapped(tmp_path):
    from core import tts_engine
    from core.tts_engine import FFmpegNotFoundError
    fake = _make_fake_provider("edge")

    def _no_ffmpeg(text, voice, output_file):
        raise FileNotFoundError(2, "ffmpeg not found")

    fake.synthesize_section.side_effect = _no_ffmpeg
    with patch.object(tts_engine, "EdgeProvider", return_value=fake):
        with pytest.raises(FFmpegNotFoundError, match="ffmpeg"):
            tts_engine.synthesize(_script([_section(1, "x")]), tmp_path / "out.mp3", provider="edge")
