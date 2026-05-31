"""Layer 5: TTS Engine - 音频合成。

Script → MP3 / M4A 文件

工作流:
  1. 解析 voice（CLI 参数 > provider 默认值）
  2. 构造 EdgeProvider 实例
  3. 临时目录内逐段 retry 调用 `provider.synthesize_section`，落 tmp MP3
  4. pydub 加 pause_before/after 静音 → 串联 → 导出最终 MP3 或 M4A（含章节标记）

ADR 关联: 0003（Edge-TTS for MVP）/ 0005（Edge-TTS GPL 不传染）。
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from core.schemas import Script
from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS
from core.tts_providers.base import (
    FFmpegNotFoundError,
    TTSConfigError,
    TTSError,
    TTSProvider,
    get_retryable_exceptions,
)
from core.tts_providers.edge import EdgeProvider

DEFAULT_VOICE = PROVIDERS["edge"].default_voice

__all__ = [
    "DEFAULT_VOICE",
    "FFmpegNotFoundError",
    "TTSConfigError",
    "TTSError",
    "combine_and_export",
    "synthesize",
]


# ---------------------------------------------------------------------------
# 顶层入口
# ---------------------------------------------------------------------------

def synthesize(
    script: Script,
    output_path: Path,
    *,
    provider: str | None = None,
    voice: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    max_retries: int = 3,
    timeout_sec: float = 120.0,
    output_format: str = "mp3",
    voice_map: dict[str, str] | None = None,
    cover_image: bytes | None = None,
) -> Path:
    """Synthesize Script to MP3/M4A.

    voice_map: optional per-speaker voice override for podcast mode.
        e.g. {"host_a": "zh-CN-YunyangNeural", "host_b": "zh-CN-XiaoxiaoNeural"}
        When a section's .speaker is in voice_map, that voice is used instead of
        the global voice.
    """
    name = provider or DEFAULT_PROVIDER
    if name not in PROVIDERS:
        raise TTSConfigError(f"未知 provider {name!r}，目前支持: {sorted(PROVIDERS.keys())}")

    cfg = PROVIDERS[name]
    voice_resolved = voice if voice else cfg.default_voice

    if not script.sections:
        raise TTSError("Script.sections 为空，无可合成内容")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    provider_impl: TTSProvider = EdgeProvider()
    retryable = get_retryable_exceptions(cfg.protocol)

    try:
        from pydub import AudioSegment
    except ImportError as e:
        raise TTSError(f"pydub 未安装或 import 失败: {e}") from e

    with tempfile.TemporaryDirectory(prefix="bookvoice_tts_") as tmp_dir:
        tmp = Path(tmp_dir)
        combined = AudioSegment.empty()
        current_ms: int = 0
        chapters: list[tuple[str, int, int]] = []

        for section in script.sections:
            tmp_file = tmp / f"section_{section.id:02d}.mp3"

            # Podcast mode: per-section voice override
            section_voice = voice_resolved
            if voice_map and section.speaker and section.speaker in voice_map:
                section_voice = voice_map[section.speaker]

            try:
                _synthesize_with_retry(
                    provider_impl,
                    section.text,
                    section_voice,
                    tmp_file,
                    max_retries=max_retries,
                    retryable_excs=retryable,
                )
            except FileNotFoundError as e:
                raise FFmpegNotFoundError(
                    "pydub 找不到 ffmpeg。请安装 ffmpeg 并加入 PATH:"
                    " https://www.gyan.dev/ffmpeg/builds/ (Windows)"
                    " / brew install ffmpeg (Mac) / apt install ffmpeg (Linux)"
                ) from e
            except (TTSError, TTSConfigError):
                raise
            except Exception as e:
                raise TTSError(f"第 {section.id} 段 ({section.title!r}) 合成失败: {e}") from e

            try:
                section_audio = AudioSegment.from_mp3(str(tmp_file))
            except FileNotFoundError as e:
                raise FFmpegNotFoundError("pydub 找不到 ffmpeg，请安装并加入 PATH。") from e

            if section.pause_before_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_before_ms)
                current_ms += section.pause_before_ms

            chapter_start_ms = current_ms
            combined += section_audio
            current_ms += len(section_audio)
            chapters.append((section.title, chapter_start_ms, current_ms))

            if section.pause_after_ms > 0:
                combined += AudioSegment.silent(duration=section.pause_after_ms)
                current_ms += section.pause_after_ms

        try:
            if output_format == "m4a_chapters":
                tmp_mp3 = tmp / "combined.mp3"
                combined.export(str(tmp_mp3), format="mp3")
                meta_path = tmp / "chapters.ffmeta"
                meta_path.write_text(_build_ffmetadata(chapters), encoding="utf-8")
                _export_m4a_with_chapters(tmp_mp3, meta_path, output_path)
            else:
                combined.export(str(output_path), format="mp3")
        except FileNotFoundError as e:
            raise FFmpegNotFoundError("导出音频需要 ffmpeg，请安装并加入 PATH。") from e

    if cover_image:
        _embed_cover_art(output_path, cover_image)

    return output_path


def _synthesize_with_retry(
    provider: TTSProvider,
    text: str,
    voice: str,
    output_file: Path,
    *,
    max_retries: int,
    retryable_excs: tuple[type[BaseException], ...],
) -> None:
    def _call() -> None:
        provider.synthesize_section(text, voice, output_file)

    if not retryable_excs:
        _call()
        return

    retried = retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=1, max=16),
        retry=retry_if_exception_type(retryable_excs),
        reraise=True,
    )(_call)
    retried()


# ---------------------------------------------------------------------------
# M4A 章节导出辅助
# ---------------------------------------------------------------------------

def _build_ffmetadata(chapters: list[tuple[str, int, int]]) -> str:
    lines = [";FFMETADATA1\n"]
    for title, start_ms, end_ms in chapters:
        safe_title = title.replace("=", "\\=").replace(";", "\\;").replace("#", "\\#")
        lines.append(
            f"\n[CHAPTER]\nTIMEBASE=1/1000\nSTART={start_ms}\nEND={end_ms}\ntitle={safe_title}\n"
        )
    return "".join(lines)


def _export_m4a_with_chapters(mp3_path: Path, meta_path: Path, output_path: Path) -> None:
    result = subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(mp3_path),
            "-i", str(meta_path),
            "-map_metadata", "1",
            "-map", "0:a",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(output_path),
        ],
        capture_output=True,
    )
    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace")[-300:]
        raise TTSError(f"ffmpeg M4A 转换失败 (exit={result.returncode}): {stderr}")


def _embed_cover_art(output_path: Path, cover_data: bytes) -> None:
    """Embed cover image into MP3 via ID3 APIC frame (best-effort, never raises)."""
    try:
        from mutagen.id3 import ID3, APIC
        from mutagen.id3 import error as ID3Error
        try:
            tags = ID3(str(output_path))
        except ID3Error:
            tags = ID3()
        tags.delall("APIC")
        mime = "image/png" if cover_data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover_data))
        tags.save(str(output_path))
    except Exception:
        pass


def combine_and_export(
    parts: list[tuple[str, Path]],
    output_path: Path,
    output_format: str = "mp3",
    cover_image: bytes | None = None,
) -> None:
    """Combine a list of (chapter_title, mp3_path) into a single output file.

    For m4a_chapters format, chapter markers are embedded so players can jump
    between sections.  For mp3, a single concatenated MP3 is written.
    """
    try:
        from pydub import AudioSegment
    except ImportError as e:
        raise TTSError(f"pydub 未安装: {e}") from e

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    combined = AudioSegment.empty()
    chapters: list[tuple[str, int, int]] = []
    current_ms = 0

    for title, path in parts:
        path = Path(path)
        if not path.exists():
            continue
        try:
            seg = AudioSegment.from_mp3(str(path))
        except Exception as e:
            raise TTSError(f"加载临时音频段失败 ({path.name}): {e}") from e
        chapters.append((title, current_ms, current_ms + len(seg)))
        combined += seg
        current_ms += len(seg)

    if not chapters:
        raise TTSError("无有效音频段，无法合并输出")

    try:
        if output_format == "m4a_chapters":
            with tempfile.TemporaryDirectory(prefix="bookvoice_combine_") as td:
                td_path = Path(td)
                tmp_mp3 = td_path / "combined.mp3"
                combined.export(str(tmp_mp3), format="mp3")
                meta_path = td_path / "chapters.ffmeta"
                meta_path.write_text(_build_ffmetadata(chapters), encoding="utf-8")
                _export_m4a_with_chapters(tmp_mp3, meta_path, output_path)
        else:
            combined.export(str(output_path), format="mp3")
    except FileNotFoundError as e:
        raise FFmpegNotFoundError("合并导出需要 ffmpeg，请安装并加入 PATH。") from e

    if cover_image:
        _embed_cover_art(output_path, cover_image)
