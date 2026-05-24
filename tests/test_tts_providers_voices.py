"""T2 (web-dashboard) 验收 — TTSProviderConfig.available_voices 字段。

约束(specs/web-dashboard design 3.3 决策 4):
- Edge 列 5 个常用中文 voice,首项 == default_voice
- CosyVoice 列 8 个预置音色,首项 == default_voice
- 字段类型为 tuple(不可变),旧 P2-TTS-1 测试零回归
"""
from __future__ import annotations

from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS


def test_edge_available_voices_has_five_with_default_first():
    cfg = PROVIDERS["edge"]
    assert len(cfg.available_voices) == 5
    assert cfg.available_voices[0] == cfg.default_voice


def test_cosyvoice_available_voices_has_eight_with_default_first():
    cfg = PROVIDERS["cosyvoice"]
    assert len(cfg.available_voices) == 8
    assert cfg.available_voices[0] == cfg.default_voice


def test_default_voice_in_available_voices_for_each_provider():
    for name in ("edge", "cosyvoice"):
        cfg = PROVIDERS[name]
        assert cfg.default_voice in cfg.available_voices, (
            f"{name}: default_voice {cfg.default_voice!r} 必须在 available_voices 内"
        )


def test_available_voices_is_tuple_not_list():
    for name in ("edge", "cosyvoice"):
        assert isinstance(PROVIDERS[name].available_voices, tuple)


def test_existing_p2_tts1_fields_untouched():
    """抽样 3 个 P2-TTS-1 关键断言,确认旧字段值未动。"""
    assert PROVIDERS["edge"].needs_api_key is False
    assert PROVIDERS["cosyvoice"].api_key_env == "SILICONFLOW_API_KEY"
    assert DEFAULT_PROVIDER == "cosyvoice"
