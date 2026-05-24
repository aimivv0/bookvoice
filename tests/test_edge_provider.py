"""EdgeProvider 单元测试。

Mock 策略:patch `edge_tts.Communicate`,fake 的 `save()` 写一个非空占位 bytes 到 output_file。
不依赖 pydub 也不依赖 ffmpeg — EdgeProvider 只负责落盘 MP3,拼接是顶层的事。
"""
from __future__ import annotations

from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Fake edge_tts.Communicate
# ---------------------------------------------------------------------------

_RECORD: list[tuple[str, str, str]] = []


class _FakeCommunicate:
    """记录 (text, voice, file_path);save 时写 16 字节占位 MP3 bytes。"""

    def __init__(self, text: str, voice: str):
        self._text = text
        self._voice = voice

    async def save(self, file_path: str) -> None:
        Path(file_path).write_bytes(b"FAKE_MP3_BYTES__")
        _RECORD.append((self._text, self._voice, file_path))


@pytest.fixture(autouse=True)
def _reset_record():
    _RECORD.clear()
    yield
    _RECORD.clear()


@pytest.fixture
def fake_edge_tts(monkeypatch):
    import edge_tts

    monkeypatch.setattr(edge_tts, "Communicate", _FakeCommunicate)


# ---------------------------------------------------------------------------
# 测试
# ---------------------------------------------------------------------------

def test_name_attr():
    from core.tts_providers.edge import EdgeProvider

    assert EdgeProvider.name == "edge"
    assert EdgeProvider().name == "edge"


def test_synthesize_writes_file_and_records_args(tmp_path, fake_edge_tts):
    from core.tts_providers.edge import EdgeProvider

    out = tmp_path / "out.mp3"
    EdgeProvider().synthesize_section("你好", "zh-CN-YunyangNeural", out)

    assert out.exists()
    assert out.stat().st_size > 0
    assert len(_RECORD) == 1
    text, voice, file_path = _RECORD[0]
    assert text == "你好"
    assert voice == "zh-CN-YunyangNeural"
    assert file_path == str(out)


def test_voice_pass_through(tmp_path, fake_edge_tts):
    """voice 参数应原样透传给 edge_tts.Communicate。"""
    from core.tts_providers.edge import EdgeProvider

    out = tmp_path / "x.mp3"
    EdgeProvider().synthesize_section("x", "zh-CN-YunxiNeural", out)

    assert _RECORD[0][1] == "zh-CN-YunxiNeural"


def test_implements_protocol():
    """EdgeProvider 应满足 TTSProvider Protocol(runtime_checkable)。"""
    from core.tts_providers.base import TTSProvider
    from core.tts_providers.edge import EdgeProvider

    assert isinstance(EdgeProvider(), TTSProvider)


def test_save_error_bubbles(tmp_path, monkeypatch):
    """底层 save 抛错应原样冒泡,provider 不做任何包装。"""
    import edge_tts

    class BoomCommunicate:
        def __init__(self, text, voice):
            pass

        async def save(self, file_path):
            raise RuntimeError("boom")

    monkeypatch.setattr(edge_tts, "Communicate", BoomCommunicate)

    from core.tts_providers.edge import EdgeProvider

    with pytest.raises(RuntimeError, match="boom"):
        EdgeProvider().synthesize_section("x", "zh-CN-YunyangNeural", tmp_path / "x.mp3")
