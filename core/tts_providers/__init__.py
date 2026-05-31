"""TTS Provider 子包 — Edge-TTS 唯一内置 provider。

业务侧只 import `core.tts_engine`，不直接 import 本子包内符号（AGENTS.md 5.3）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TTSProtocol = Literal["edge", "openai_compat"]


@dataclass(frozen=True)
class TTSProviderConfig:
    name: str
    protocol: TTSProtocol
    base_url: str | None
    api_key_env: str | None
    base_url_env: str | None
    default_voice: str
    default_model: str | None
    response_format: str
    needs_api_key: bool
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
            # ── Mandarin (Mainland) Male ──
            "zh-CN-YunyangNeural",      # 云扬 — 专业播报男声（默认）
            "zh-CN-YunxiNeural",        # 云希 — 阳光少年
            "zh-CN-YunjianNeural",      # 云健 — 浑厚成熟男声
            "zh-CN-YunfengNeural",      # 云枫 — 低沉磁性男声
            "zh-CN-YunhaoNeural",       # 云皓 — 亲和力男声
            "zh-CN-YunjieNeural",       # 云杰 — 活力男声
            "zh-CN-YunzeNeural",        # 云泽 — 成熟稳重男声
            # ── Mandarin (Mainland) Female ──
            "zh-CN-XiaoxiaoNeural",     # 晓晓 — 温柔知性女声
            "zh-CN-XiaoyiNeural",       # 晓伊 — 活泼少女
            "zh-CN-XiaochenNeural",     # 晓辰 — 轻柔女声
            "zh-CN-XiaohanNeural",      # 晓涵 — 平和女声
            "zh-CN-XiaomengNeural",     # 晓梦 — 温暖女声
            "zh-CN-XiaomoNeural",       # 晓墨 — 悠扬女声
            "zh-CN-XiaoqiuNeural",      # 晓秋 — 成熟女声
            "zh-CN-XiaorouNeural",      # 晓柔 — 柔和女声
            "zh-CN-XiaoruiNeural",      # 晓睿 — 专业女声
            "zh-CN-XiaoshuangNeural",   # 晓双 — 童声
            "zh-CN-XiaoxuanNeural",     # 晓萱 — 大气女声
            "zh-CN-XiaozhenNeural",     # 晓甄 — 专业新闻女声
            "zh-CN-XiuniuNeural",       # 晓妞 — 元气女声
            # ── Regional Dialects ──
            "zh-CN-liaoning-XiaobeiNeural",   # 晓北 — 东北方言女声
            "zh-CN-shaanxi-XiaoniNeural",     # 晓妮 — 陕西方言女声
            # ── Traditional Chinese (Taiwan) ──
            "zh-TW-HsiaoChenNeural",    # 曉臻 — 台湾女声
            "zh-TW-YunJheNeural",       # 雲哲 — 台湾男声
            "zh-TW-HsiaoYuNeural",      # 曉雨 — 台湾活泼女声
            # ── Cantonese (Hong Kong) ──
            "zh-HK-HiuMaanNeural",      # 曉曼 — 粤语女声
            "zh-HK-WanLungNeural",      # 雲龍 — 粤语男声
            "zh-HK-HiuGaaiNeural",      # 曉佳 — 粤语年轻女声
        ),
    ),
}

DEFAULT_PROVIDER = "edge"
