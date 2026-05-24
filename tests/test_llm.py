"""LLM 抽象层单元测试。

不需要真实 API key 与网络。用 unittest.mock 替换 anthropic.Anthropic。
"""
from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest


def _fake_response(
    text: str = "hi",
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> SimpleNamespace:
    """构造 Anthropic API 的假返回。"""
    return SimpleNamespace(
        content=[SimpleNamespace(text=text, type="text")],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


@pytest.fixture
def fake_keys(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-deepseek-key")
    monkeypatch.setenv("ZHIPU_API_KEY", "fake-zhipu-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-claude-key")


# ----------------------------------------------------------------------------
# 配置错误路径
# ----------------------------------------------------------------------------

def test_unknown_provider_raises():
    from core.llm import LLM, LLMConfigError
    with pytest.raises(LLMConfigError, match="Unknown provider"):
        LLM(provider="invalid")


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    from core.llm import LLM, LLMConfigError
    with pytest.raises(LLMConfigError, match="Missing API key"):
        LLM(provider="deepseek")


def test_explicit_api_key_overrides_env(monkeypatch):
    """显式传入 api_key 应该绕开环境变量。"""
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with patch("anthropic.Anthropic") as mock_anth:
        from core.llm import LLM
        LLM(provider="deepseek", api_key="explicit-key")
    assert mock_anth.call_args.kwargs["api_key"] == "explicit-key"


# ----------------------------------------------------------------------------
# provider 路由 (base_url + api key 来源)
# ----------------------------------------------------------------------------

@pytest.mark.parametrize(
    "provider,expected_base_url,key_env,expected_default_model",
    [
        ("deepseek", "https://api.deepseek.com/anthropic", "DEEPSEEK_API_KEY", "deepseek-chat"),
        ("glm", "https://open.bigmodel.cn/api/anthropic", "ZHIPU_API_KEY", "glm-4-flash"),
        ("claude", None, "ANTHROPIC_API_KEY", "claude-sonnet-4-6"),
    ],
)
def test_provider_routes_correctly(
    fake_keys, provider, expected_base_url, key_env, expected_default_model
):
    with patch("anthropic.Anthropic") as mock_anth:
        from core.llm import LLM
        llm = LLM(provider=provider)
    kwargs = mock_anth.call_args.kwargs
    assert kwargs["base_url"] == expected_base_url
    assert kwargs["api_key"] == os.environ[key_env]
    assert llm.model == expected_default_model


def test_explicit_base_url_overrides_provider_default(fake_keys):
    with patch("anthropic.Anthropic") as mock_anth:
        from core.llm import LLM
        LLM(provider="deepseek", base_url="https://custom.example.com")
    assert mock_anth.call_args.kwargs["base_url"] == "https://custom.example.com"


def test_explicit_model_overrides_provider_default(fake_keys):
    with patch("anthropic.Anthropic"):
        from core.llm import LLM
        llm = LLM(provider="deepseek", model="deepseek-coder")
    assert llm.model == "deepseek-coder"


# ----------------------------------------------------------------------------
# chat 调用
# ----------------------------------------------------------------------------

def test_chat_returns_text_and_tokens(fake_keys):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        mock_anth.return_value.messages.create.return_value = _fake_response(
            text="hello", input_tokens=12, output_tokens=8
        )
        llm = LLM(provider="deepseek")
        resp = llm.chat([LLMMessage(role="user", content="hi")])

    assert resp.text == "hello"
    assert resp.input_tokens == 12
    assert resp.output_tokens == 8
    assert resp.model == "deepseek-chat"


def test_chat_extracts_system_message(fake_keys):
    """role=system 应该被提取到 system 参数,不进 messages 数组。"""
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.return_value = _fake_response()
        llm = LLM(provider="deepseek")
        llm.chat(
            [
                LLMMessage(role="system", content="you are a helper"),
                LLMMessage(role="user", content="hi"),
            ]
        )
    call_kwargs = client.messages.create.call_args.kwargs
    assert call_kwargs["system"] == "you are a helper"
    assert call_kwargs["messages"] == [{"role": "user", "content": "hi"}]


def test_chat_multiple_system_messages_joined(fake_keys):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.return_value = _fake_response()
        llm = LLM(provider="deepseek")
        llm.chat(
            [
                LLMMessage(role="system", content="A"),
                LLMMessage(role="system", content="B"),
                LLMMessage(role="user", content="hi"),
            ]
        )
    assert client.messages.create.call_args.kwargs["system"] == "A\n\nB"


def test_chat_explicit_system_overrides_message(fake_keys):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.return_value = _fake_response()
        llm = LLM(provider="deepseek")
        llm.chat(
            [LLMMessage(role="system", content="A"), LLMMessage(role="user", content="hi")],
            system="B",
        )
    assert client.messages.create.call_args.kwargs["system"] == "B"


def test_chat_no_system_omits_param(fake_keys):
    """没 system 时不应传 system 参数 (有的 provider 不接受 system=None)。"""
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.return_value = _fake_response()
        llm = LLM(provider="deepseek")
        llm.chat([LLMMessage(role="user", content="hi")])
    assert "system" not in client.messages.create.call_args.kwargs


def test_chat_passes_temperature_and_max_tokens(fake_keys):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.return_value = _fake_response()
        llm = LLM(provider="deepseek")
        llm.chat([LLMMessage(role="user", content="hi")], temperature=0.3, max_tokens=1024)
    kwargs = client.messages.create.call_args.kwargs
    assert kwargs["temperature"] == 0.3
    assert kwargs["max_tokens"] == 1024


# ----------------------------------------------------------------------------
# 重试
# ----------------------------------------------------------------------------

def test_chat_retries_on_transient_error(fake_keys):
    """瞬时错误应该重试到成功。"""
    from anthropic import APIConnectionError
    from core.llm import LLM
    from core.schemas import LLMMessage

    fake_conn_err = APIConnectionError(request=None)  # type: ignore[arg-type]
    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.side_effect = [
            fake_conn_err,
            fake_conn_err,
            _fake_response(text="ok"),
        ]
        # 调短退避以加速测试
        with patch("core.llm.wait_exponential", return_value=lambda _: 0):
            llm = LLM(provider="deepseek", max_retries=3)
            resp = llm.chat([LLMMessage(role="user", content="hi")])
    assert resp.text == "ok"
    assert client.messages.create.call_count == 3


def test_chat_non_retryable_error_bubbles(fake_keys):
    """非重试型错误立刻抛出,不重试。"""
    from core.llm import LLM
    from core.schemas import LLMMessage

    class BoomError(Exception):
        pass

    with patch("anthropic.Anthropic") as mock_anth:
        client = mock_anth.return_value
        client.messages.create.side_effect = BoomError("not retryable")
        llm = LLM(provider="deepseek", max_retries=3)
        with pytest.raises(BoomError):
            llm.chat([LLMMessage(role="user", content="hi")])
    assert client.messages.create.call_count == 1


# ============================================================================
# Custom provider (OpenAI 兼容中转站,ADR 0006)
# ============================================================================

def _fake_openai_response(
    text: str = "hi",
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
) -> SimpleNamespace:
    """构造 OpenAI Chat Completions 假返回。"""
    msg = SimpleNamespace(content=text, role="assistant")
    choice = SimpleNamespace(message=msg, finish_reason="stop", index=0)
    return SimpleNamespace(
        choices=[choice],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )


@pytest.fixture
def custom_env(monkeypatch):
    monkeypatch.setenv("BOOKVOICE_LLM_API_KEY", "fake-custom-key")
    monkeypatch.setenv("BOOKVOICE_LLM_BASE_URL", "https://proxy.example.com/v1")
    monkeypatch.setenv("BOOKVOICE_LLM_MODEL", "gpt-4o-mini")


# ----------------------------------------------------------------------------
# 配置错误
# ----------------------------------------------------------------------------

def test_custom_missing_base_url_raises(monkeypatch):
    monkeypatch.setenv("BOOKVOICE_LLM_API_KEY", "k")
    monkeypatch.setenv("BOOKVOICE_LLM_MODEL", "m")
    monkeypatch.delenv("BOOKVOICE_LLM_BASE_URL", raising=False)
    from core.llm import LLM, LLMConfigError
    with pytest.raises(LLMConfigError, match="base URL"):
        LLM(provider="custom")


def test_custom_missing_model_raises(monkeypatch):
    monkeypatch.setenv("BOOKVOICE_LLM_API_KEY", "k")
    monkeypatch.setenv("BOOKVOICE_LLM_BASE_URL", "https://x")
    monkeypatch.delenv("BOOKVOICE_LLM_MODEL", raising=False)
    from core.llm import LLM, LLMConfigError
    with pytest.raises(LLMConfigError, match="model"):
        LLM(provider="custom")


def test_custom_missing_api_key_raises(monkeypatch):
    monkeypatch.setenv("BOOKVOICE_LLM_BASE_URL", "https://x")
    monkeypatch.setenv("BOOKVOICE_LLM_MODEL", "m")
    monkeypatch.delenv("BOOKVOICE_LLM_API_KEY", raising=False)
    from core.llm import LLM, LLMConfigError
    with pytest.raises(LLMConfigError, match="Missing API key"):
        LLM(provider="custom")


# ----------------------------------------------------------------------------
# OpenAI 客户端构造
# ----------------------------------------------------------------------------

def test_custom_constructs_openai_client_with_env_values(custom_env):
    with patch("openai.OpenAI") as mock_oai:
        from core.llm import LLM
        llm = LLM(provider="custom")
    kwargs = mock_oai.call_args.kwargs
    assert kwargs["api_key"] == "fake-custom-key"
    assert kwargs["base_url"] == "https://proxy.example.com/v1"
    assert llm.model == "gpt-4o-mini"
    assert llm.protocol == "openai"


def test_custom_explicit_args_override_env(custom_env):
    with patch("openai.OpenAI") as mock_oai:
        from core.llm import LLM
        llm = LLM(
            provider="custom",
            model="claude-sonnet-4-5",
            api_key="explicit-key",
            base_url="https://other.example.com/v1",
        )
    kwargs = mock_oai.call_args.kwargs
    assert kwargs["api_key"] == "explicit-key"
    assert kwargs["base_url"] == "https://other.example.com/v1"
    assert llm.model == "claude-sonnet-4-5"


# ----------------------------------------------------------------------------
# chat 调用 (OpenAI 协议)
# ----------------------------------------------------------------------------

def test_custom_chat_returns_text_and_tokens(custom_env):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("openai.OpenAI") as mock_oai:
        client = mock_oai.return_value
        client.chat.completions.create.return_value = _fake_openai_response(
            text="hello", prompt_tokens=20, completion_tokens=8
        )
        llm = LLM(provider="custom")
        resp = llm.chat([LLMMessage(role="user", content="hi")])
    assert resp.text == "hello"
    assert resp.input_tokens == 20
    assert resp.output_tokens == 8
    assert resp.model == "gpt-4o-mini"


def test_custom_chat_keeps_system_in_messages(custom_env):
    """OpenAI 协议下 system 作为 messages 数组中的一条,不抽出顶层。"""
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("openai.OpenAI") as mock_oai:
        client = mock_oai.return_value
        client.chat.completions.create.return_value = _fake_openai_response()
        llm = LLM(provider="custom")
        llm.chat(
            [
                LLMMessage(role="system", content="you are helpful"),
                LLMMessage(role="user", content="hi"),
            ]
        )
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["messages"] == [
        {"role": "system", "content": "you are helpful"},
        {"role": "user", "content": "hi"},
    ]
    # OpenAI 不接受顶层 system 参数
    assert "system" not in kwargs


def test_custom_chat_system_override_replaces_message(custom_env):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("openai.OpenAI") as mock_oai:
        client = mock_oai.return_value
        client.chat.completions.create.return_value = _fake_openai_response()
        llm = LLM(provider="custom")
        llm.chat(
            [
                LLMMessage(role="system", content="A"),
                LLMMessage(role="user", content="hi"),
            ],
            system="B",
        )
    kwargs = client.chat.completions.create.call_args.kwargs
    # override 取代原始 system,只保留 user
    assert kwargs["messages"] == [
        {"role": "system", "content": "B"},
        {"role": "user", "content": "hi"},
    ]


def test_custom_chat_passes_temperature_and_max_tokens(custom_env):
    from core.llm import LLM
    from core.schemas import LLMMessage
    with patch("openai.OpenAI") as mock_oai:
        client = mock_oai.return_value
        client.chat.completions.create.return_value = _fake_openai_response()
        llm = LLM(provider="custom")
        llm.chat([LLMMessage(role="user", content="hi")], temperature=0.3, max_tokens=1024)
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["temperature"] == 0.3
    assert kwargs["max_tokens"] == 1024
    assert kwargs["model"] == "gpt-4o-mini"


# ----------------------------------------------------------------------------
# 重试 (OpenAI 异常)
# ----------------------------------------------------------------------------

def test_custom_chat_retries_on_transient_error(custom_env):
    from openai import APIConnectionError as OpenAIConnErr
    from core.llm import LLM
    from core.schemas import LLMMessage

    fake_err = OpenAIConnErr(request=None)  # type: ignore[arg-type]
    with patch("openai.OpenAI") as mock_oai:
        client = mock_oai.return_value
        client.chat.completions.create.side_effect = [
            fake_err,
            fake_err,
            _fake_openai_response(text="ok"),
        ]
        with patch("core.llm.wait_exponential", return_value=lambda _: 0):
            llm = LLM(provider="custom", max_retries=3)
            resp = llm.chat([LLMMessage(role="user", content="hi")])
    assert resp.text == "ok"
    assert client.chat.completions.create.call_count == 3
