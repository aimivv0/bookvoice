"""core/pipeline.py — 五层 Pipeline 的唯一发起点。

CLI(`cli.py`)与 Web(`web.py`)都消费本模块的 generator,UI 层只负责
参数收集与展示,业务逻辑 DRY。

事件顺序:parser → analyzer → router → script_gen → notes_gen(可选) → tts(可选)
每层 yield 两次:`(layer, "start")` 与 `(layer, "done", elapsed, detail)`。
generator 终结时 yield 一次 `PipelineResult`。

output_type:
  "audio"   — default, same as before: script + TTS → audio file
  "notes"   — skip TTS, generate Markdown notes instead
  "both"    — audio + notes
  "podcast" — two-host dialogue script + TTS with dual voices
"""
from __future__ import annotations

import json
import re
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator, Literal

from core.analyzer import analyze
from core.llm import LLM
from core.notes_gen import generate_notes
from core.parser import parse
from core.schemas import BookAnalysis, ParsedBook, Script
from core.script_gen import generate as script_generate
from core.script_gen import generate_chapter_detail
from core.script_gen import generate_podcast
from core.style_router import route
from core.tts_engine import combine_and_export, synthesize
from core.tts_providers.base import FFmpegNotFoundError, TTSError

PipelineLayer   = Literal["parser", "analyzer", "router", "script_gen", "notes_gen", "tts"]
PipelineStatus  = Literal["start", "done", "skipped"]
OutputType      = Literal["audio", "notes", "both", "podcast", "deep_chapters"]


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PipelineRequest:
    """Unified parameter bundle for the five-layer pipeline."""

    input_path: Path
    output_path: Path
    skill: str = "auto"
    depth: str = "standard"
    duration_min: int | None = None
    no_tts: bool = False
    output_format: str = "mp3"
    output_type: OutputType = "audio"    # NEW: audio | notes | both | podcast

    # LLM config
    llm_provider: str | None = None
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None

    # TTS config
    tts_provider: str | None = None
    tts_voice: str | None = None
    tts_api_key: str | None = None
    # Podcast dual-voice config
    podcast_voice_a: str | None = None   # host_a voice (default: YunyangNeural)
    podcast_voice_b: str | None = None   # host_b voice (default: XiaoxiaoNeural)

    # Cancel support: set this event to interrupt a running pipeline
    cancel_event: threading.Event | None = field(default=None, compare=False, hash=False)


@dataclass(frozen=True)
class PipelineEvent:
    """Per-layer execution event for UI progress rendering."""

    layer: PipelineLayer
    status: PipelineStatus
    elapsed_sec: float = 0.0
    detail: str = ""


@dataclass(frozen=True)
class PipelineResult:
    """Yielded once at generator termination."""

    book: ParsedBook
    analysis: BookAnalysis
    skill_used: str
    script: Script
    output_path: Path
    total_elapsed_sec: float
    tts_skipped: bool = False
    script_fallback_path: Path | None = None
    notes_path: Path | None = None    # NEW: path to generated .md notes file


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run(request: PipelineRequest) -> Iterator[PipelineEvent | PipelineResult]:
    """Run the pipeline and yield events + one final PipelineResult.

    Supports cancellation via request.cancel_event.
    """
    t0 = time.time()

    def _cancelled() -> bool:
        return request.cancel_event is not None and request.cancel_event.is_set()

    def _check_cancel() -> None:
        if _cancelled():
            raise RuntimeError("任务已被用户取消。")

    # ── Layer 1: Parser ──
    yield PipelineEvent("parser", "start")
    _check_cancel()
    t = time.time()
    book = parse(request.input_path)
    yield PipelineEvent(
        "parser", "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"{book.metadata.title or '—'} · {len(book.chapters)}章 · "
            f"{book.metadata.word_count // 1000 if book.metadata.word_count else '?'}k字"
        ),
    )

    # ── LLM construction (shared across layers) ──
    llm_kwargs: dict = {"timeout_sec": 180.0}
    if request.llm_provider is not None:
        llm_kwargs["provider"] = request.llm_provider
    if request.llm_api_key is not None:
        llm_kwargs["api_key"] = request.llm_api_key
    if request.llm_base_url is not None:
        llm_kwargs["base_url"] = request.llm_base_url
    if request.llm_model is not None:
        llm_kwargs["model"] = request.llm_model
    llm = LLM(**llm_kwargs)

    # ── Duration calculation ──
    if request.depth == "overview":
        duration_min = 20
    elif request.depth == "deep":
        duration_min = 75
    elif request.duration_min is not None:
        duration_min = request.duration_min
    else:
        duration_min = max(20, min(book.metadata.word_count // 1500, 90))

    # ── Layer 2: Analyzer ──
    yield PipelineEvent("analyzer", "start")
    _check_cancel()
    t = time.time()
    analysis = analyze(book, llm=llm)
    yield PipelineEvent(
        "analyzer", "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"{analysis.book_type} · {analysis.confidence:.0%} · "
            f"{len(analysis.core_themes)}主题"
        ),
    )

    output_type = request.output_type if not request.no_tts else (
        "notes" if request.output_type == "notes" else "audio"
    )
    # --no-tts legacy compat: treat as audio but skip TTS
    needs_audio      = output_type in ("audio", "both", "podcast", "deep_chapters")
    needs_notes      = output_type in ("notes", "both")
    is_podcast       = output_type == "podcast"
    is_deep_chapters = output_type == "deep_chapters"

    # ── Layer 3: Style Router ──
    yield PipelineEvent("router", "start")
    _check_cancel()
    t = time.time()
    if is_podcast:
        skill_used = "podcast"
    elif is_deep_chapters:
        skill_used = route(analysis) if request.skill == "auto" else request.skill
    elif request.skill != "auto":
        skill_used = request.skill
    else:
        skill_used = route(analysis)
    yield PipelineEvent("router", "done", elapsed_sec=time.time() - t, detail=skill_used)

    # ── Layer 4: Script Generator ──
    yield PipelineEvent("script_gen", "start")
    _check_cancel()
    t = time.time()
    if is_podcast:
        script = generate_podcast(analysis, book.metadata, duration_min, llm=llm)
    elif is_deep_chapters:
        # For deep_chapters: generate overview script first (15 min)
        script = script_generate(
            analysis, book.metadata, skill_used,
            duration_min=15,
            llm=llm, depth="overview"
        )
    else:
        script = script_generate(
            analysis, book.metadata, skill_used, duration_min, llm=llm, depth=request.depth
        )
    yield PipelineEvent(
        "script_gen", "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"{len(script.sections)}段 · {script.total_words}字 · "
            f"约{script.estimated_duration_sec / 60:.0f}分钟"
        ),
    )

    # ── Notes Generation (optional) ──
    notes_path: Path | None = None
    if needs_notes:
        yield PipelineEvent("notes_gen", "start")
        _check_cancel()
        t = time.time()
        notes_md = generate_notes(analysis, book.metadata, llm=llm)
        notes_filename = _build_notes_filename(book.metadata)
        notes_path = request.output_path.parent / notes_filename
        notes_path.write_text(notes_md, encoding="utf-8")
        yield PipelineEvent(
            "notes_gen", "done",
            elapsed_sec=time.time() - t,
            detail=f"{len(notes_md)} chars → {notes_path.name}",
        )
    else:
        yield PipelineEvent("notes_gen", "skipped")

    # ── Layer 5: TTS ──
    if request.no_tts or not needs_audio:
        _write_script_json(script, request.output_path)
        yield PipelineEvent("tts", "skipped", detail="no-tts" if request.no_tts else "notes-only")
    else:
        tts_kwargs: dict = {
            "provider": request.tts_provider,
            "voice": request.tts_voice,
            "api_key": request.tts_api_key,
            "output_format": request.output_format,
            "cover_image": getattr(book.metadata, "cover_image", None),
        }
        if is_podcast:
            from core.tts_providers import PROVIDERS as TTS_PROVIDERS
            default_va = "zh-CN-YunyangNeural"
            default_vb = "zh-CN-XiaoxiaoNeural"
            tts_kwargs["voice_map"] = {
                "host_a": request.podcast_voice_a or default_va,
                "host_b": request.podcast_voice_b or default_vb,
            }

        if is_deep_chapters:
            # Deep chapters: synthesize overview + per-chapter → single combined file
            # with embedded chapter markers (M4A) or plain concatenated MP3.
            tts_base = {
                "provider": request.tts_provider,
                "voice": request.tts_voice,
                "api_key": request.tts_api_key,
                "output_format": "mp3",   # temp files always MP3
                "cover_image": None,
            }

            tmp_parts: list[tuple[str, Path]] = []

            # Overview synthesis
            yield PipelineEvent("tts", "start")
            _check_cancel()
            t = time.time()
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as _f:
                ov_tmp = Path(_f.name)
            try:
                synthesize(script, ov_tmp, **tts_base)
            except (TTSError, FFmpegNotFoundError):
                ov_tmp.unlink(missing_ok=True)
                _write_script_json(script, request.output_path.with_suffix(".script.json"))
                raise
            tmp_parts.append(("概览", ov_tmp))
            yield PipelineEvent("tts", "done", elapsed_sec=time.time() - t,
                                detail=f"概览 {ov_tmp.stat().st_size // 1024}KB")

            # Per-chapter synthesis
            for chapter in book.chapters:
                _check_cancel()
                yield PipelineEvent("tts", "start")
                t_ch = time.time()
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as _f:
                    ch_tmp = Path(_f.name)
                try:
                    ch_script = generate_chapter_detail(
                        chapter, analysis, book.metadata, duration_min=10, llm=llm
                    )
                    synthesize(ch_script, ch_tmp, **tts_base)
                    ch_title = (chapter.title or f"第{chapter.index}章").strip()[:40]
                    tmp_parts.append((ch_title, ch_tmp))
                    yield PipelineEvent("tts", "done", elapsed_sec=time.time() - t_ch,
                                        detail=f"第{chapter.index}章")
                except Exception as e:
                    ch_tmp.unlink(missing_ok=True)
                    yield PipelineEvent("tts", "done", elapsed_sec=time.time() - t_ch,
                                        detail=f"第{chapter.index}章失败")

            # Combine all parts into single output file
            yield PipelineEvent("tts", "start")
            t_combine = time.time()
            try:
                combine_and_export(
                    tmp_parts,
                    request.output_path,
                    output_format=request.output_format,
                    cover_image=getattr(book.metadata, "cover_image", None),
                )
            finally:
                for _, p in tmp_parts:
                    p.unlink(missing_ok=True)
            size_kb = (
                request.output_path.stat().st_size // 1024
                if request.output_path.exists() else 0
            )
            yield PipelineEvent("tts", "done", elapsed_sec=time.time() - t_combine,
                                detail=f"合并 {len(tmp_parts)} 段 · {size_kb}KB")

        else:
            # Regular (non-deep_chapters) synthesis
            yield PipelineEvent("tts", "start")
            _check_cancel()
            t = time.time()
            try:
                synthesize(script, request.output_path, **tts_kwargs)
            except (TTSError, FFmpegNotFoundError):
                fallback = request.output_path.with_suffix(".script.json")
                _write_script_json(script, fallback)
                raise
            size_kb = (
                request.output_path.stat().st_size / 1024
                if request.output_path.exists() else 0.0
            )
            yield PipelineEvent("tts", "done", elapsed_sec=time.time() - t, detail=f"{size_kb:.0f}KB")

    # ── Final result ──
    yield PipelineResult(
        book=book,
        analysis=analysis,
        skill_used=skill_used,
        script=script,
        output_path=request.output_path,
        total_elapsed_sec=time.time() - t0,
        tts_skipped=request.no_tts or not needs_audio,
        script_fallback_path=None,
        notes_path=notes_path,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_notes_filename(metadata) -> str:
    """Build notes filename: {title}-{author}-笔记.md"""
    title  = _safe(metadata.title  or "book")
    author = _safe(metadata.author or "")
    parts  = [title]
    if author:
        nat = _safe(metadata.author_nationality or "")
        parts.append(f"[{nat}]{author}" if nat else author)
    if getattr(metadata, "pub_date", ""):
        parts.append(_safe(metadata.pub_date))
    parts.append("笔记")
    return "-".join(p for p in parts if p) + ".md"


def _safe(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', s).strip(' .')
    return s[:40]


def _write_script_json(script: Script, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(script)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
