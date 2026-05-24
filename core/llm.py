"""LLM 抽象层。

所有 LLM 调用必须通过本模块。业务代码**禁止**直接 import `anthropic` / `openai` 等 SDK。

支持两种协议:
- `anthropic`(ADR 0001): DeepSeek / GLM-4-Flash / Claude,通过 Anthropic API 兼容层
- `openai`(ADR 0006): 用户自定义中转站 / freemodel(OpenAI 兼容)

切换 provider 只改 `provider=` 参数或环境变量,无需改业务代码。

用法:
    # 三家内置
    llm = LLM(provider="deepseek")
    # 中转站(需先在 .env 配 BOOKVOICE_LLM_BASE_URL / API_KEY / MODEL)
    llm = LLM(provider="custom")

    from core.schemas import LLMMessage
    resp = llm.chat([LLMMessage(role="user", content="你好")])
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from core.schemas import LLMMessage, LLMResponse

Protocol = Literal["anthropic", "openai"]


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    protocol: Protocol
    base_url: str | None  # None = 用 SDK 默认 (anthropic) 或要求用户提供 (openai)
    api_key_env: str
    default_model: str | None  # None = 要求用户显式提供


PROVIDERS: dict[str, ProviderConfig] = {
    "deepseek": ProviderConfig(
        name="deepseek",
        protocol="anthropic",
        base_url="https://api.deepseek.com/anthropic",
        api_key_env="DEEPSEEK_API_KEY",
        default_model="deepseek-chat",
    ),
    "glm": ProviderConfig(
        name="glm",
        protocol="anthropic",
        base_url="https://open.bigmodel.cn/api/anthropic",
        api_key_env="ZHIPU_API_KEY",
        default_model="glm-4-flash",
    ),
    "claude": ProviderConfig(
        name="claude",
        protocol="anthropic",
        base_url=None,
        api_key_env="ANTHROPIC_API_KEY",
        default_model="claude-sonnet-4-6",
    ),
    "custom": ProviderConfig(
        name="custom",
        protocol="openai",
        base_url=None,  # 必须通过 BOOKVOICE_LLM_BASE_URL 或构造参数提供
        api_key_env="BOOKVOICE_LLM_API_KEY",
        default_model=None,  # 必须通过 BOOKVOICE_LLM_MODEL 或构造参数提供
    ),
}


class LLMError(Exception):
    """LLM 调用相关错误的基类。"""


class LLMConfigError(LLMError):
    """配置错误 (provider 无效 / 缺 api key / custom 缺 base_url 或 model)。"""


def _build_http_client(timeout_sec: float):
    """构造 LLM 专用 httpx 客户端。

    `trust_env=False` 跳过 env 变量与 Windows 注册表的代理设置 —
    这两类代理常会在 Windows 上把 LLM API 调用导向本地代理工具(Clash/V2Ray 等),
    在很多场景下导致 SSL 握手失败。如确实需要走代理,可显式给 LLM 传 http_client。
    """
    import httpx

    return httpx.Client(trust_env=False, timeout=timeout_sec)


class LLM:
    """统一 LLM 客户端。

    通过 protocol 字段分派:
    - anthropic: 使用 anthropic SDK,system message 提取到顶层参数
    - openai: 使用 openai SDK,system message 留在 messages 数组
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
        self.protocol: Protocol = cfg.protocol
        self.max_retries = max_retries
        self.timeout_sec = timeout_sec

        self.model = self._resolve_model(cfg, model)
        resolved_key = self._resolve_api_key(cfg, api_key)
        resolved_base_url = self._resolve_base_url(cfg, base_url)

        if cfg.protocol == "anthropic":
            from anthropic import Anthropic

            self._client = Anthropic(
                api_key=resolved_key,
                base_url=resolved_base_url,
                timeout=timeout_sec,
                max_retries=0,
                http_client=_build_http_client(timeout_sec),
            )
        else:  # openai
            from openai import OpenAI

            self._client = OpenAI(
                api_key=resolved_key,
                base_url=resolved_base_url,
                timeout=timeout_sec,
                max_retries=0,
                http_client=_build_http_client(timeout_sec),
            )

        self._retryable_excs = _retryable_exceptions(cfg.protocol)

    # ------------------------------------------------------------------ #
    # 配置解析
    # ------------------------------------------------------------------ #

    def _resolve_model(self, cfg: ProviderConfig, explicit: str | None) -> str:
        if explicit:
            return explicit
        if cfg.name == "custom":
            env_model = os.getenv("BOOKVOICE_LLM_MODEL")
            if env_model:
                return env_model
        if cfg.default_model:
            return cfg.default_model
        raise LLMConfigError(
            f"Provider {cfg.name!r} 需要显式指定 model "
            f"(constructor model= 或 BOOKVOICE_LLM_MODEL 环境变量)"
        )

    def _resolve_api_key(self, cfg: ProviderConfig, explicit: str | None) -> str:
        key = explicit or os.getenv(cfg.api_key_env)
        if not key:
            raise LLMConfigError(
                f"Missing API key for provider {cfg.name!r}: "
                f"set {cfg.api_key_env} in environment or pass api_key="
            )
        return key

    def _resolve_base_url(
        self, cfg: ProviderConfig, explicit: str | None
    ) -> str | None:
        if explicit is not None:
            return explicit
        if cfg.name == "custom":
            env_url = os.getenv("BOOKVOICE_LLM_BASE_URL")
            if env_url:
                return env_url
            raise LLMConfigError(
                "Provider 'custom' 需要 base URL "
                "(constructor base_url= 或 BOOKVOICE_LLM_BASE_URL 环境变量)"
            )
        return cfg.base_url

    # ------------------------------------------------------------------ #
    # 公开 API
    # ------------------------------------------------------------------ #

    def chat(
        self,
        messages: list[LLMMessage],
        *,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """同步对话调用,瞬时错误自动重试(1s → 4s → 16s 退避)。"""
        if self.protocol == "anthropic":
            call = self._build_anthropic_call(
                messages, system=system, temperature=temperature, max_tokens=max_tokens
            )
        else:
            call = self._build_openai_call(
                messages, system=system, temperature=temperature, max_tokens=max_tokens
            )

        if self._retryable_excs:
            retried = retry(
                stop=stop_after_attempt(self.max_retries),
                wait=wait_exponential(multiplier=1, min=1, max=16),
                retry=retry_if_exception_type(self._retryable_excs),
                reraise=True,
            )(call)
            return retried()
        return call()

    # ------------------------------------------------------------------ #
    # Anthropic 协议
    # ------------------------------------------------------------------ #

    def _build_anthropic_call(
        self,
        messages: list[LLMMessage],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
    ):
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
            return _parse_anthropic_response(resp, model=self.model)

        return _call

    # ------------------------------------------------------------------ #
    # OpenAI 协议
    # ------------------------------------------------------------------ #

    def _build_openai_call(
        self,
        messages: list[LLMMessage],
        *,
        system: str | None,
        temperature: float,
        max_tokens: int,
    ):
        api_messages = _to_openai_messages(messages, system_override=system)

        def _call() -> LLMResponse:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=api_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return _parse_openai_response(resp, model=self.model)

        return _call


# ---------------------------------------------------------------------------
# 消息格式转换
# ---------------------------------------------------------------------------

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


def _to_openai_messages(
    messages: list[LLMMessage],
    *,
    system_override: str | None = None,
) -> list[dict]:
    """LLMMessage → OpenAI API 格式。

    OpenAI 把 system 作为 messages 数组中的一条。
    若 system_override 给了,则丢弃原始 system 消息,把 override 作为开头 system。
    """
    if system_override is not None:
        out: list[dict] = [{"role": "system", "content": system_override}]
        for m in messages:
            if m.role != "system":
                out.append({"role": m.role, "content": m.content})
        return out
    return [{"role": m.role, "content": m.content} for m in messages]


# ---------------------------------------------------------------------------
# 响应解析
# ---------------------------------------------------------------------------

def _parse_anthropic_response(resp, *, model: str) -> LLMResponse:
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


def _parse_openai_response(resp, *, model: str) -> LLMResponse:
    choices = getattr(resp, "choices", None) or []
    text = ""
    if choices:
        message = getattr(choices[0], "message", None)
        if message is not None:
            text = getattr(message, "content", "") or ""
    usage = getattr(resp, "usage", None)
    return LLMResponse(
        text=text,
        input_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
        output_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
        model=model,
    )


# ---------------------------------------------------------------------------
# 重试异常类型
# ---------------------------------------------------------------------------

def _retryable_exceptions(protocol: Protocol) -> tuple[type[BaseException], ...]:
    """对应 protocol 下应该重试的瞬时异常。

    延迟引用,避免 SDK 未装时模块本身 import 失败。
    """
    if protocol == "anthropic":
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
    # openai
    try:
        from openai import (
            APIConnectionError,
            APITimeoutError,
            InternalServerError,
            RateLimitError,
        )
        return (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
    except ImportError:
        return ()
