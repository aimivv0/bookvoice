"""TTS provider 契约 + 异常体系 + retry 异常工厂。

设计要点(参考 design 第 3.2 节):
- `TTSProvider` 用 `typing.Protocol` 而非 ABC(structural typing,与 `core/llm.py` 同构)
- `@runtime_checkable` 让测试可以用 `isinstance(x, TTSProvider)` 验证
- 异常体系**新定义在本文件**;`core/tts_engine.py` 暂时保留同名异常(P1 代码未动),
  T6a 时再把 tts_engine.py 改为从本文件 re-export 以统一类型
- `get_retryable_exceptions` 与 `core/llm.py::_retryable_exceptions` 同构:延迟 import,
  SDK 缺失时返回空 tuple
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class TTSProvider(Protocol):
    """单个 provider 的实现契约。Provider 不感知 pydub / pause / 拼接,只负责把
    一段文本以指定 voice 落盘为 MP3 文件。
    """

    name: str  # "edge" | "cosyvoice"

    def synthesize_section(
        self,
        text: str,
        voice: str,
        output_file: Path,
    ) -> None:
        """合成单段文本到指定 MP3 文件路径。

        Args:
            text: 段落文本(已剥离前后空格)
            voice: voice ID(原样传给底层 SDK,不做跨 provider 翻译)
            output_file: 落盘的 MP3 路径(provider 自行决定写入方式)

        Raises:
            TTSError: 永久失败(认证错 / 不可重试错)
            其他 SDK 异常: 由外层 retry 装饰器决定是否重试
        """
        ...


class TTSError(Exception):
    """TTS 合成相关错误的基类。"""


class TTSConfigError(TTSError):
    """配置错误(未知 provider / 缺 api key / 显式 provider 但配置不全)。"""


class FFmpegNotFoundError(TTSError):
    """pydub 找不到 ffmpeg(用户没装系统级 ffmpeg)。"""


def get_retryable_exceptions(protocol: str) -> tuple[type[BaseException], ...]:
    """返回指定 protocol 下应该重试的瞬时异常类型 tuple。

    与 `core/llm.py::_retryable_exceptions` 同构。延迟 import 避免 SDK 缺失时
    本模块 import 失败,SDK 找不到时返回空 tuple(由调用方决定是否绕过 retry)。

    - `"openai_compat"` → openai SDK 的连接 / 超时 / 限流 / 5xx 异常
    - 其他(含 `"edge"` 与未知 protocol):`(TimeoutError, OSError)`
      (Py3.11+ `asyncio.TimeoutError` 已是 `TimeoutError` 别名)
    """
    if protocol == "openai_compat":
        try:
            from openai import (
                APIConnectionError,
                APITimeoutError,
                InternalServerError,
                RateLimitError,
            )
        except ImportError:
            return ()
        return (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
    return (TimeoutError, OSError)
