"""TTS Engine 单元测试。

不依赖真实 Edge-TTS API / 网络。mock:
- edge_tts.Communicate(text, voice).save() → 写一段最小有效 MP3 占位
- pydub 的 AudioSegment 实际工作(用 silent 拼接,需 ffmpeg)

如果运行环境没装 ffmpeg,这些测试会被 skip(pydub 在 import_mp3 时报错)。
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from unittest.mock import patch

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
# Fake edge_tts.Communicate:写一段最小 silent MP3 到目标路径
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
# 辅助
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


# ---------------------------------------------------------------------------
# 正常路径
# ---------------------------------------------------------------------------

def test_synthesize_single_section(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    script = _script([_section(1, "你好世界")])
    result = synthesize(script, out)
    assert result == out
    assert out.exists()
    assert out.stat().st_size > 0
    # edge_tts 被调用了一次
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
    synthesize(_script(sections), out)
    assert out.exists()
    assert len(_FAKE_COMMUNICATE_RECORD) == 3
    # 顺序保持
    texts = [r[0] for r in _FAKE_COMMUNICATE_RECORD]
    assert texts == ["第一段文本", "第二段文本", "第三段文本"]


def test_voice_override(tmp_path, fake_edge_tts):
    from core.tts_engine import synthesize

    out = tmp_path / "out.mp3"
    synthesize(
        _script([_section(1, "测试")]),
        out,
        voice="zh-CN-YunxiNeural",
    )
    assert _FAKE_COMMUNICATE_RECORD[0][1] == "zh-CN-YunxiNeural"


def test_output_parent_dir_created(tmp_path, fake_edge_tts):
    """父目录不存在时应自动创建。"""
    from core.tts_engine import synthesize

    out = tmp_path / "deep" / "nested" / "dir" / "out.mp3"
    synthesize(_script([_section(1, "x")]), out)
    assert out.exists()


def test_pause_affects_total_duration(tmp_path, fake_edge_tts):
    """加大 pause_after_ms 应让最终 MP3 时长变长。"""
    from pydub import AudioSegment

    from core.tts_engine import synthesize

    short = tmp_path / "short.mp3"
    synthesize(_script([_section(1, "x", pause_after_ms=0)]), short)
    short_dur = len(AudioSegment.from_mp3(str(short)))

    long_ = tmp_path / "long.mp3"
    synthesize(_script([_section(1, "x", pause_after_ms=2000)]), long_)
    long_dur = len(AudioSegment.from_mp3(str(long_)))

    # 长版本应该比短版本多 ~2000ms (允许 ±200ms 抖动)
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
    )
    total = len(AudioSegment.from_mp3(str(out)))
    # 50ms 内容 + 1000+1000ms 静音 ≈ 2050ms
    assert total > 1900
    assert total < 2300


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_empty_sections_raises(tmp_path, fake_edge_tts):
    from core.tts_engine import TTSError, synthesize

    with pytest.raises(TTSError, match="为空"):
        synthesize(_script([]), tmp_path / "out.mp3")


def test_section_synthesis_failure_wrapped(tmp_path, monkeypatch):
    """单段合成抛错应被包装成 TTSError,并指明哪一段。"""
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
        )
