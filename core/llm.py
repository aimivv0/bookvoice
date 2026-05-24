"""LLM 抽象层。

所有 LLM 调用必须通过本模块。业务代码**禁止**直接 import `anthropic` 等 SDK。

见 ADR 0001:DeepSeek / GLM-4-Flash / Claude 三家都通过 Anthropic API 兼容层接入,
切换 provider 只改 `base_url` + `api_key`,无需改业务代码。

用法:
    from core.llm import LLM
    from core.schemas import LLMMessage

    llm = LLM(provider="deepseek")
    resp = llm.chat([LLMMessage(role="user", content="你好")])
    print(resp.text, resp.input_tokens, resp.output_tokens)
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from core.schemas import LLMMessage, LLMResponse


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str | None  # None = 用 SDK 默认 (api.anthropic.com)
    api_key_env: str
    default_model: str


PROVIDERS: dict[str, ProviderConfig] = {
    "deepseek": ProviderConfig(
        name="deepseek",
        base_url="https://api.deepseek.com/anthropic",
        api_key_env="DEEPSEEK_API_KEY",
        default_model="deepseek-chat",
    ),
    "glm": ProviderConfig(
        name="glm",
        base_url="https://open.bigmodel.cn/api/anthropic",
        api_key_env="ZHIPU_API_KEY",
        default_model="glm-4-flash",
    ),
    "claude": ProviderConfig(
        name="claude",
        base_url=None,
        api_key_env="ANTHROPIC_API_KEY",
        default_model="claude-sonnet-4-6",
    ),
}


class LLMError(Exception):
    """LLM 调用相关错误的基类。"""


class LLMConfigError(LLMError):
    """配置错误 (provider 无效 / 缺 api key)。"""


class LLM:
    """统一 LLM 客户端。

    通过 Anthropic SDK + base_url 切换支持 DeepSeek / GLM / Claude。
    """

    def __init__(
        self,
        provider: str = "deepseek",
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        max_retries: int = 3,
        timeout_sec: float = 60.0,
    ) -> None:
        if provider not in PROVIDERS:
            raise LLMConfigError(
                f"Unknown provider {provider!r}; expected one of {list(PROVIDERS)}"
            )

        cfg = PROVIDERS[provider]
        self.provider = provider
        self.model = model or cfg.default_model
        self.max_retries = max_retries
        self.timeout_sec = timeout_sec

        resolved_key = api_key or os.getenv(cfg.api_key_env)
        if not resolved_key:
            raise LLMConfigError(
                f"Missing API key for provider {provider!r}: "
                f"set {cfg.api_key_env} in environment or pass api_key="
            )

        from anthropic import Anthropic

        self._client = Anthropic(
            api_key=resolved_key,
            base_url=base_url if base_url is not None else cfg.base_url,
            timeout=timeout_sec,
            max_retries=0,
        )
        self._retryable_excs = _retryable_exceptions()

    def chat(
        self,
        messages: list[LLMMessage],
        *,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """同步对话调用,瞬时错误自动重试 (1s → 4s → 16s 退避)。"""
        api_messages, system_extracted = _to_anthropic_messages(messages)
        effective_system = system if system is not None else system_extracted

        def _call() -> LLMResponse:
            kwargs: dict = {
                "model": self.model,
                "messages": api_messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if effective_system:
                kwargs["system"] = effective_system
            resp = self._client.messages.create(**kwargs)
            return _parse_response(resp, model=self.model)

        if self._retryable_excs:
            retried = retry(
                stop=stop_after_attempt(self.max_retries),
                wait=wait_exponential(multiplier=1, min=1, max=16),
                retry=retry_if_exception_type(self._retryable_excs),
                reraise=True,
            )(_call)
            return retried()
        return _call()


def _to_anthropic_messages(
    messages: list[LLMMessage],
) -> tuple[list[dict], str | None]:
    """LLMMessage → Anthropic API 格式。

    Anthropic 的 system message 不在 messages 数组里,而是顶层参数。
    本函数把 role=system 提取拼接,其余转为 {"role": "user"|"assistant", ...}。
    """
    system_parts: list[str] = []
    api_messages: list[dict] = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content)
        else:
            api_messages.append({"role": m.role, "content": m.content})
    return api_messages, ("\n\n".join(system_parts) if system_parts else None)


def _parse_response(resp, *, model: str) -> LLMResponse:
    """从 Anthropic API 返回提取文本与 token 数。"""
    parts: list[str] = []
    for block in resp.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    usage = getattr(resp, "usage", None)
    return LLMResponse(
        text="".join(parts),
        input_tokens=getattr(usage, "input_tokens", 0) if usage else 0,
        output_tokens=getattr(usage, "output_tokens", 0) if usage else 0,
        model=model,
    )


def _retryable_exceptions() -> tuple[type[BaseException], ...]:
    """应该重试的 Anthropic 异常类型。

    延迟引用,避免 anthropic 未装时模块本身 import 失败。
    """
    try:
        from anthropic import (
            APIConnectionError,
            APITimeoutError,
            InternalServerError,
            RateLimitError,
        )
        return (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
    except ImportError:
        return ()
