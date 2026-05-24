"""T2 验收 — TTSProviderConfig 数据类 + PROVIDERS 配置表。"""
from __future__ import annotations

import dataclasses

import pytest

from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS, TTSProviderConfig


def test_providers_has_exactly_edge_and_cosyvoice():
    assert set(PROVIDERS.keys()) == {"edge", "cosyvoice"}


def test_edge_provider_config_values():
    cfg = PROVIDERS["edge"]
    assert cfg.name == "edge"
    assert cfg.protocol == "edge"
    assert cfg.needs_api_key is False
    assert cfg.default_voice == "zh-CN-YunyangNeural"
    assert cfg.api_key_env is None
    assert cfg.base_url is None
    assert cfg.default_model is None


def test_cosyvoice_provider_config_values():
    cfg = PROVIDERS["cosyvoice"]
    assert cfg.name == "cosyvoice"
    assert cfg.protocol == "openai_compat"
    assert cfg.needs_api_key is True
    assert cfg.default_voice == "FunAudioLLM/CosyVoice2-0.5B:alex"
    assert cfg.base_url == "https://api.siliconflow.com/v1"
    assert cfg.api_key_env == "SILICONFLOW_API_KEY"
    assert cfg.base_url_env == "SILICONFLOW_BASE_URL"
    assert cfg.default_model == "FunAudioLLM/CosyVoice2-0.5B"


def test_both_providers_use_mp3_response_format():
    assert PROVIDERS["edge"].response_format == "mp3"
    assert PROVIDERS["cosyvoice"].response_format == "mp3"


def test_default_provider_is_cosyvoice():
    assert DEFAULT_PROVIDER == "cosyvoice"
    assert DEFAULT_PROVIDER in PROVIDERS


def test_config_is_frozen_dataclass():
    cfg = PROVIDERS["edge"]
    # frozen=True 让赋值抛 FrozenInstanceError(继承自 AttributeError)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.name = "mutated"  # type: ignore[misc]


def test_config_is_actual_dataclass_instance():
    """TTSProviderConfig 必须是 dataclass(避免误用普通 class)。"""
    assert dataclasses.is_dataclass(TTSProviderConfig)
    assert dataclasses.is_dataclass(PROVIDERS["edge"])
