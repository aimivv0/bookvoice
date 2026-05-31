"""TTSProviderConfig.available_voices 字段测试（Edge-TTS 唯一内置 provider）。"""
from __future__ import annotations

from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS


def test_edge_available_voices_has_five_with_default_first():
    cfg = PROVIDERS["edge"]
    assert len(cfg.available_voices) >= 5   # expanded to 28+ voices
    assert cfg.available_voices[0] == cfg.default_voice


def test_default_voice_in_available_voices():
    cfg = PROVIDERS["edge"]
    assert cfg.default_voice in cfg.available_voices


def test_available_voices_is_tuple():
    assert isinstance(PROVIDERS["edge"].available_voices, tuple)


def test_default_provider_is_edge():
    assert DEFAULT_PROVIDER == "edge"


def test_edge_needs_no_api_key():
    assert PROVIDERS["edge"].needs_api_key is False
