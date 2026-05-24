"""Layer 5: TTS Engine - 音频合成。

Script → MP3 文件 (+ 可选 SRT 字幕)

Edge-TTS (zh-CN-YunyangNeural 主声,见 ADR 0003)
仅作为外部进程调用 Microsoft Azure TTS,不构成 GPL 传染 (见 ADR 0005)。

完整实现见 P1-7。
"""
from __future__ import annotations

from pathlib import Path

from core.schemas import Script


def synthesize(script: Script, output_path: Path) -> Path:
    """把 Script 合成为音频文件,返回输出路径。

    Raises:
        NotImplementedError: P1-7 尚未实现
    """
    raise NotImplementedError("Layer 5 TTS Engine 将在 P1-7 实现")
