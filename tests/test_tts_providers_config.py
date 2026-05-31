"""TTSProviderConfig 数据类 + PROVIDERS 配置表测试。"""
from __future__ import annotations

import dataclasses

import pytest

from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS, TTSProviderConfig


def test_providers_has_only_edge():
    assert set(PROVIDERS.keys()) == {"edge"}


def test_edge_provider_config_values():
    cfg = PROVIDERS["edge"]
    assert cfg.name == "edge"
    assert cfg.protocol == "edge"
    assert cfg.needs_api_key is False
    assert cfg.default_voice == "zh-CN-YunyangNeural"
    assert cfg.api_key_env is None
    assert cfg.base_url is None
    assert cfg.default_model is None


def test_edge_response_format_is_mp3():
    assert PROVIDERS["edge"].response_format == "mp3"


def test_default_provider_is_edge():
    assert DEFAULT_PROVIDER == "edge"
    assert DEFAULT_PROVIDER in PROVIDERS


def test_config_is_frozen_dataclass():
    cfg = PROVIDERS["edge"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.name = "mutated"  # type: ignore[misc]


def test_config_is_actual_dataclass_instance():
    assert dataclasses.is_dataclass(TTSProviderConfig)
    assert dataclasses.is_dataclass(PROVIDERS["edge"])
