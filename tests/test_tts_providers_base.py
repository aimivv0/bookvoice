"""T3 验收 — TTSProvider Protocol + 异常体系 + retry 异常工厂。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from core.tts_providers.base import (
    FFmpegNotFoundError,
    TTSConfigError,
    TTSError,
    TTSProvider,
    get_retryable_exceptions,
)


# -------- 异常体系 --------

def test_ttsconfigerror_is_ttserror_subclass():
    assert issubclass(TTSConfigError, TTSError)


def test_ffmpegnotfounderror_is_ttserror_subclass():
    assert issubclass(FFmpegNotFoundError, TTSError)


# -------- Protocol --------

class _FakeProvider:
    """实现 TTSProvider 协议的 fake 类(structural typing,不继承 Protocol)。"""

    name = "fake"

    def synthesize_section(self, text: str, voice: str, output_file: Path) -> None:
        output_file.write_bytes(b"")


class _NotAProvider:
    """缺 `synthesize_section` 方法,不该被识别为 TTSProvider。"""

    name = "fake"


def test_protocol_is_runtime_checkable_and_recognizes_structural_match():
    # @runtime_checkable 允许 isinstance 做 structural check
    assert isinstance(_FakeProvider(), TTSProvider)


def test_protocol_rejects_class_missing_method():
    assert not isinstance(_NotAProvider(), TTSProvider)


# -------- get_retryable_exceptions --------

def test_openai_compat_includes_rate_limit_error():
    import openai

    excs = get_retryable_exceptions("openai_compat")
    assert openai.RateLimitError in excs
    # 同时含其余 3 个(便于回归)
    assert openai.APIConnectionError in excs
    assert openai.APITimeoutError in excs
    assert openai.InternalServerError in excs


def test_openai_compat_returns_empty_when_sdk_unavailable(monkeypatch):
    """模拟 openai SDK 找不到(ImportError):返回空 tuple,不抛。"""
    # 删除已 import 的 openai 子模块,让 from openai import ... 重新走 import
    for mod_name in list(sys.modules):
        if mod_name == "openai" or mod_name.startswith("openai."):
            monkeypatch.delitem(sys.modules, mod_name, raising=False)
    # 把 openai 标为 None,触发 ImportError
    monkeypatch.setitem(sys.modules, "openai", None)

    excs = get_retryable_exceptions("openai_compat")
    assert excs == ()


def test_edge_protocol_returns_timeout_and_oserror():
    assert get_retryable_exceptions("edge") == (TimeoutError, OSError)


def test_unknown_protocol_defaults_to_edge_branch():
    """未知 protocol 走 else 分支,与 edge 同(TimeoutError, OSError)。"""
    assert get_retryable_exceptions("unknown") == (TimeoutError, OSError)


# -------- Protocol 自身 metadata 检查(可选保护) --------

def test_protocol_declares_synthesize_section_method():
    # 防止误删 / 改名 — synthesize_section 必须是 Protocol 的成员
    # Protocol 成员名集合在 __annotations__(属性) 或 dir 里;此处取最稳的 dir 检查
    assert "synthesize_section" in dir(TTSProvider)
