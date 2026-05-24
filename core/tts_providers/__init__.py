"""TTS Provider 子包 — 抽象层 + 各家具体实现。

职责:
- 注册可用 provider(`PROVIDERS` 表)
- 定义 `TTSProvider` Protocol 契约与异常体系(在 `base.py`)
- 具体 provider 实现:`edge.py`、`cosyvoice.py`

业务侧只 import `core.tts_engine`,**不直接 import 本子包内符号**(AGENTS.md 5.3)。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TTSProtocol = Literal["edge", "openai_compat"]


@dataclass(frozen=True)
class TTSProviderConfig:
    """单个 TTS provider 的静态配置。

    与 `core/llm.py::ProviderConfig` 同构。所有可调参数都在表里集中维护,
    具体 provider 类只负责"接 voice + 调底层 SDK + 落盘",不感知默认值。
    """

    name: str                       # "edge" | "cosyvoice"
    protocol: TTSProtocol           # "edge" → edge_tts SDK; "openai_compat" → openai SDK
    base_url: str | None            # cosyvoice → SiliconFlow URL;edge → None
    api_key_env: str | None         # cosyvoice → "SILICONFLOW_API_KEY";edge → None
    base_url_env: str | None        # cosyvoice → "SILICONFLOW_BASE_URL"(可选 override)
    default_voice: str              # 该 provider 的默认 voice
    default_model: str | None       # cosyvoice → 模型 ID;edge → None
    response_format: str            # 输出格式,统一 "mp3"
    needs_api_key: bool             # edge → False;cosyvoice → True
    # UI 友好的 voice 选项列表,首项约定与 default_voice 一致(见 specs/web-dashboard 决策 4)。
    # 默认空 tuple 以保证旧代码与旧测试零回归。
    available_voices: tuple[str, ...] = ()


PROVIDERS: dict[str, TTSProviderConfig] = {
    "edge": TTSProviderConfig(
        name="edge",
        protocol="edge",
        base_url=None,
        api_key_env=None,
        base_url_env=None,
        default_voice="zh-CN-YunyangNeural",
        default_model=None,
        response_format="mp3",
        needs_api_key=False,
        available_voices=(
            "zh-CN-YunyangNeural",     # default(沉稳男声)
            "zh-CN-XiaoxiaoNeural",    # 温柔女声
            "zh-CN-YunxiNeural",       # 阳光少年
            "zh-CN-YunjianNeural",     # 浑厚男声
            "zh-CN-XiaoyiNeural",      # 活泼少女
        ),
    ),
    "cosyvoice": TTSProviderConfig(
        name="cosyvoice",
        protocol="openai_compat",
        base_url="https://api.siliconflow.com/v1",
        api_key_env="SILICONFLOW_API_KEY",
        base_url_env="SILICONFLOW_BASE_URL",
        default_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
        default_model="FunAudioLLM/CosyVoice2-0.5B",
        response_format="mp3",
        needs_api_key=True,
        available_voices=(
            "FunAudioLLM/CosyVoice2-0.5B:alex",     # default
            "FunAudioLLM/CosyVoice2-0.5B:anna",
            "FunAudioLLM/CosyVoice2-0.5B:bella",
            "FunAudioLLM/CosyVoice2-0.5B:benjamin",
            "FunAudioLLM/CosyVoice2-0.5B:charles",
            "FunAudioLLM/CosyVoice2-0.5B:claire",
            "FunAudioLLM/CosyVoice2-0.5B:david",
            "FunAudioLLM/CosyVoice2-0.5B:diana",
        ),
    ),
}


DEFAULT_PROVIDER = "cosyvoice"
"""默认 provider。无 SILICONFLOW_API_KEY 时由 tts_engine 自动 fallback 到 edge(见 design 4.2)。"""
