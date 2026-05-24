"""Edge-TTS provider 实现。

Edge-TTS 是 GPL-3 客户端,仅外部调用 Microsoft Azure TTS,不构成传染(ADR 0005)。

本 provider 只负责"接 voice + 调底层 SDK + 落盘",不感知 pause / pydub / 拼接 —
那些是顶层 `core/tts_engine.py` 的事。retry 也不在本层做(交给顶层装饰器)。
"""
from __future__ import annotations

import asyncio
from pathlib import Path


class EdgeProvider:
    """Edge-TTS 实现 — 原 `tts_engine._synthesize_section` / `_edge_tts_save` 逻辑迁过来。

    与 `TTSProvider` Protocol 结构兼容(duck typing,无需显式继承)。
    """

    name = "edge"

    def synthesize_section(self, text: str, voice: str, output_file: Path) -> None:
        asyncio.run(self._save(text, voice, output_file))

    async def _save(self, text: str, voice: str, output_file: Path) -> None:
        import edge_tts

        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(output_file))
