"""SiliconFlow CosyVoice 2 provider 实现。

走 openai SDK 的 `audio.speech.with_streaming_response.create` 接口(SiliconFlow
官方文档示例就用 openai SDK,OpenAI 兼容协议)。openai 已在 ADR 0006 装好,0 新依赖。

`httpx.Client(trust_env=False)` 跳过 Windows 注册表代理(P1 已踩过的坑,见 design 风险 5)。

retry 与异常分类不在本层做 — 顶层 `core/tts_engine.py` 用 tenacity + `get_retryable_exceptions`
统一管,与 LLM 路径同构(decision 3)。
"""
from __future__ import annotations

from pathlib import Path

import httpx
from openai import OpenAI


class CosyVoiceProvider:
    """SiliconFlow CosyVoice 2 实现(OpenAI 兼容协议)。

    与 `TTSProvider` Protocol 结构兼容(duck typing,无需显式继承)。
    """

    name = "cosyvoice"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_sec: float,
    ) -> None:
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_sec,
            max_retries=0,  # 重试在外层装饰器统一管
            http_client=httpx.Client(trust_env=False, timeout=timeout_sec),
        )
        self._model = model

    def synthesize_section(self, text: str, voice: str, output_file: Path) -> None:
        with self._client.audio.speech.with_streaming_response.create(
            model=self._model,
            voice=voice,
            input=text,
            response_format="mp3",
        ) as response:
            response.stream_to_file(str(output_file))
