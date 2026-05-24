"""Layer 5: TTS Engine - 音频合成。

Script → MP3 文件

工作流:
  1. 按 sections 顺序,每段独立合成到临时 MP3(Edge-TTS,zh-CN-YunyangNeural)
  2. 用 pydub 加载每段 + pause_before/after 静音
  3. 串联所有段为单个 AudioSegment → 导出最终 MP3

Edge-TTS 是 GPL-3 客户端,仅外部调用 Microsoft Azure TTS,不构成传染(ADR 0005)。
pydub 需要系统级 ffmpeg(MIT/LGPL,需用户自装)。

emotion 字段当前不映射 SSML(Edge-TTS 中文 voice 支持有限),P2 再加 SSML 调速/调高。
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from core.schemas import Script, ScriptSection

DEFAULT_VOICE = "zh-CN-YunyangNeural"


class TTSError(Exception):
    """TTS 合成相关错误的基类。"""


class FFmpegNotFoundError(TTSError):
    """ffmpeg 未在系统 PATH 中找到。"""


def synthesize(
    script: Script,
    output_path: Path,
    *,
    voice: str = DEFAULT_VOICE,
) -> Path:
    """把 Script 合成为单个 MP3 文件。

    Args:
        script: Script Generator 输出(含 sections + pause 信息)
        output_path: MP3 文件落盘位置(若父目录不存在会创建)
        voice: Edge-TTS 声音名,默认 zh-CN-YunyangNeural

    Returns:
        实际写入的 output_path(同传入)

    Raises:
        TTSError: 脚本为空 / 单段合成失败 / 拼接失败
        FFmpegNotFoundError: pydub 找不到 ffmpeg(用户没装)
    """
    if not script.sections:
        raise TTSError("Script.sections 为空,无可合成内容")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 延迟 import:pydub 在 import 时就会检查 ffmpeg,但本函数被 import 时不应失败
    try:
        from pydub import AudioSegment
        from pydub.silence import detect_silence  # noqa: F401  仅用于触发 import 检查
    except ImportError as e:
        raise TTSError(f"pydub 未安装或 import 失败: {e}") from e

    with tempfile.TemporaryDirectory(prefix="bookvoice_tts_") as tmp_dir:
        tmp = Path(tmp_dir)
        combined = AudioSegment.empty()
        for section in script.sections:
            try:
                section_audio = _synthesize_section(section, voice, tmp)
            except FileNotFoundError as e:
                raise FFmpegNotFoundError(
                    "pydub 找不到 ffmpeg。请安装 ffmpeg 并加入 PATH:"
                    " https://www.gyan.dev/ffmpeg/builds/ (Windows)"
                    " / brew install ffmpeg (Mac) / apt install ffmpeg (Linux)"
                ) from e
            except Exception as e:
                raise TTSError(
                    f"第 {section.id} 段 ({section.title!r}) 合成失败: {e}"
                ) from e

            if section.pause_before_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_before_ms)
            combined += section_audio
            if section.pause_after_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_after_ms)

        try:
            combined.export(str(output_path), format="mp3")
        except FileNotFoundError as e:
            raise FFmpegNotFoundError(
                "导出 MP3 需要 ffmpeg。请安装 ffmpeg 并加入 PATH。"
            ) from e

    return output_path


def _synthesize_section(section: ScriptSection, voice: str, tmp_dir: Path):
    """合成单段到临时 MP3,返回 pydub AudioSegment。"""
    from pydub import AudioSegment

    file_path = tmp_dir / f"section_{section.id:02d}.mp3"
    asyncio.run(_edge_tts_save(section.text, voice, file_path))
    return AudioSegment.from_mp3(str(file_path))


async def _edge_tts_save(text: str, voice: str, file_path: Path) -> None:
    """调 Edge-TTS 把 text 落盘为 MP3。

    Edge-TTS 是异步 API,这里 await 完成。
    """
    import edge_tts

    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(file_path))
