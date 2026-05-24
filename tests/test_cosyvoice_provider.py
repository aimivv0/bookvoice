"""CosyVoiceProvider 单元测试。

Mock 策略:
- 模块顶部 `from openai import OpenAI` + `import httpx`,patch 路径用模块本地:
  - `core.tts_providers.cosyvoice.OpenAI`
  - `core.tts_providers.cosyvoice.httpx.Client`
- mock OpenAI 返回 MagicMock client,记录 init kwargs
- `client.audio.speech.with_streaming_response.create()` 是 context manager,
  其 `__enter__` 返回 mock response,`stream_to_file` 是 MagicMock 记录调用
- httpx.Client 替换成 MagicMock 记录 init kwargs(尤其 trust_env=False)
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_openai():
    """构造一个 mock OpenAI 类,实例化时记录 kwargs 并返回一个有完整结构的 mock client。

    返回 (mock_class, captured_init_kwargs, mock_response, mock_create)。
    """
    captured_kwargs: dict = {}
    mock_response = MagicMock()  # response 实例,有 stream_to_file
    mock_cm = MagicMock()
    mock_cm.__enter__ = MagicMock(return_value=mock_response)
    mock_cm.__exit__ = MagicMock(return_value=False)
    mock_create = MagicMock(return_value=mock_cm)

    def _factory(**kwargs):
        captured_kwargs.update(kwargs)
        client = MagicMock()
        client.audio.speech.with_streaming_response.create = mock_create
        return client

    mock_class = MagicMock(side_effect=_factory)
    return mock_class, captured_kwargs, mock_response, mock_create


def _make_mock_httpx_client():
    """构造 mock httpx.Client,记录 init kwargs。"""
    captured: dict = {}

    def _factory(**kwargs):
        captured.update(kwargs)
        return MagicMock()

    mock_cls = MagicMock(side_effect=_factory)
    return mock_cls, captured


# ---------------------------------------------------------------------------
# 测试
# ---------------------------------------------------------------------------

def test_name_attr():
    """name 类属性 == 'cosyvoice'。"""
    from core.tts_providers.cosyvoice import CosyVoiceProvider

    assert CosyVoiceProvider.name == "cosyvoice"


def test_init_constructs_openai_with_expected_kwargs():
    """__init__ 应把 api_key/base_url/timeout/max_retries=0/http_client 都传给 OpenAI。"""
    mock_openai, captured_openai, _, _ = _make_mock_openai()
    mock_httpx, captured_httpx = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        CosyVoiceProvider(
            api_key="sk-test",
            base_url="https://api.siliconflow.com/v1",
            model="FunAudioLLM/CosyVoice2-0.5B",
            timeout_sec=120.0,
        )

    # OpenAI 被构造一次,关键 kwargs 正确
    assert captured_openai["api_key"] == "sk-test"
    assert captured_openai["base_url"] == "https://api.siliconflow.com/v1"
    assert captured_openai["timeout"] == 120.0
    assert captured_openai["max_retries"] == 0
    assert "http_client" in captured_openai

    # httpx.Client 被构造时 trust_env=False(Windows 代理坑)+ timeout
    assert captured_httpx["trust_env"] is False
    assert captured_httpx["timeout"] == 120.0


def test_synthesize_section_calls_create_and_stream_to_file(tmp_path):
    """合成应以正确参数调用 create(),且把结果 stream_to_file 写盘。"""
    mock_openai, _, mock_response, mock_create = _make_mock_openai()
    mock_httpx, _ = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        provider = CosyVoiceProvider(
            api_key="sk-x",
            base_url="https://api.siliconflow.com/v1",
            model="FunAudioLLM/CosyVoice2-0.5B",
            timeout_sec=60.0,
        )
        out = tmp_path / "x.mp3"
        provider.synthesize_section(
            text="你好",
            voice="FunAudioLLM/CosyVoice2-0.5B:alex",
            output_file=out,
        )

    mock_create.assert_called_once_with(
        model="FunAudioLLM/CosyVoice2-0.5B",
        voice="FunAudioLLM/CosyVoice2-0.5B:alex",
        input="你好",
        response_format="mp3",
    )
    mock_response.stream_to_file.assert_called_once_with(str(out))


def test_voice_pass_through(tmp_path):
    """voice 参数应原样进入 create()。"""
    mock_openai, _, _, mock_create = _make_mock_openai()
    mock_httpx, _ = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        provider = CosyVoiceProvider(
            api_key="sk-x", base_url="u", model="m", timeout_sec=60.0
        )
        provider.synthesize_section(
            text="x",
            voice="FunAudioLLM/CosyVoice2-0.5B:claire",
            output_file=tmp_path / "y.mp3",
        )

    assert mock_create.call_args.kwargs["voice"] == "FunAudioLLM/CosyVoice2-0.5B:claire"


def test_text_pass_through(tmp_path):
    """text 参数应原样进入 create() 的 input=。"""
    mock_openai, _, _, mock_create = _make_mock_openai()
    mock_httpx, _ = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        provider = CosyVoiceProvider(
            api_key="sk-x", base_url="u", model="m", timeout_sec=60.0
        )
        provider.synthesize_section(
            text="不同的长一点的中文段落",
            voice="v",
            output_file=tmp_path / "y.mp3",
        )

    assert mock_create.call_args.kwargs["input"] == "不同的长一点的中文段落"


def test_sdk_exception_bubbles(tmp_path):
    """SDK 异常(如 RateLimitError)应原样冒泡,不在 provider 内吞或包装。"""
    import openai

    # 自定义 mock OpenAI:create() 直接抛 RateLimitError
    captured_openai: dict = {}

    def _factory(**kwargs):
        captured_openai.update(kwargs)
        client = MagicMock()
        # 构造一个最小可用的 RateLimitError
        # openai 的 RateLimitError 签名:(message, *, response, body)
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.request = MagicMock()
        client.audio.speech.with_streaming_response.create = MagicMock(
            side_effect=openai.RateLimitError(
                message="rate limited", response=mock_response, body=None
            )
        )
        return client

    mock_openai = MagicMock(side_effect=_factory)
    mock_httpx, _ = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        provider = CosyVoiceProvider(
            api_key="sk-x", base_url="u", model="m", timeout_sec=60.0
        )
        with pytest.raises(openai.RateLimitError):
            provider.synthesize_section(
                text="x", voice="v", output_file=tmp_path / "z.mp3"
            )


def test_implements_protocol():
    """CosyVoiceProvider 实例应满足 TTSProvider Protocol(runtime_checkable)。"""
    mock_openai, _, _, _ = _make_mock_openai()
    mock_httpx, _ = _make_mock_httpx_client()

    with patch("core.tts_providers.cosyvoice.OpenAI", mock_openai), patch(
        "core.tts_providers.cosyvoice.httpx.Client", mock_httpx
    ):
        from core.tts_providers.base import TTSProvider
        from core.tts_providers.cosyvoice import CosyVoiceProvider

        provider = CosyVoiceProvider(
            api_key="x", base_url="y", model="z", timeout_sec=120.0
        )
        assert isinstance(provider, TTSProvider)
