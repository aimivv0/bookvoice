"""BookVoice Web Server (FastAPI).

Usage:
    python web.py                  # start → http://127.0.0.1:8000
    python web.py --port 8001
    python web.py --host 0.0.0.0
    python web.py --no-browser
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=True)

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from core import pipeline as pipeline_mod
from core.pipeline import PipelineRequest, PipelineResult
from core.tts_providers import PROVIDERS as TTS_PROVIDERS

SUPPORTED_EXT: tuple[str, ...] = (".epub", ".pdf", ".txt", ".md", ".markdown", ".docx")
MAX_FILE_SIZE_MB: int = 500

_ROOT        = Path(__file__).parent
_OUTPUT_DIR  = _ROOT / "output"
_JOBS_DIR    = _OUTPUT_DIR / ".jobs"
_PREFS_FILE  = _OUTPUT_DIR / ".bookvoice_prefs.json"
_HISTORY_FILE= _OUTPUT_DIR / ".history.json"

for _d in (_OUTPUT_DIR, _JOBS_DIR):
    _d.mkdir(exist_ok=True)

app = FastAPI(title="BookVoice")

# ── Once-mode shutdown state ──
_server_ref: "uvicorn.Server | None" = None
_once_mode: bool = False


async def _schedule_shutdown(delay: float = 4.0) -> None:
    """Gracefully stop the server after `delay` seconds (used in --once mode)."""
    await asyncio.sleep(delay)
    if _server_ref is not None:
        _server_ref.should_exit = True


# ─────────────────────────────────────────────────────────────────────────────
# Prefs helpers
# ─────────────────────────────────────────────────────────────────────────────

def _load_prefs() -> dict:
    try:
        return json.loads(_PREFS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_prefs(data: dict) -> None:
    _PREFS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _get_save_path() -> Path:
    prefs = _load_prefs()
    p = prefs.get("save_path", "")
    if p and Path(p).is_dir():
        return Path(p)
    return _OUTPUT_DIR


# ─────────────────────────────────────────────────────────────────────────────
# History helpers
# ─────────────────────────────────────────────────────────────────────────────

def _load_history() -> list[dict]:
    try:
        return json.loads(_HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_history(entries: list[dict]) -> None:
    _HISTORY_FILE.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")


def _append_history(entry: dict) -> None:
    entries = _load_history()
    entries.insert(0, entry)
    entries = entries[:100]   # keep last 100
    _save_history(entries)


# ─────────────────────────────────────────────────────────────────────────────
# Filename builder
# ─────────────────────────────────────────────────────────────────────────────

def _sanitize_slug(name: str) -> str:
    # Strip common source markers: (z-library.sk), (1l), (epub), trailing parentheticals
    name = re.sub(r'\s*\([^)]*(?:z-lib|z-l|1l|silo\.pub|libgen|epub|mobi|pdf)[^)]*\)', '', name, flags=re.IGNORECASE)
    name = re.sub(r'\s*\([^)]*\.[a-z]{2,4}[^)]*\)\s*$', '', name, flags=re.IGNORECASE)  # trailing (domain.tld)
    # Strip illegal filename chars
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', name).strip(' .')
    return name[:60] or "book"


def _build_book_slug(title: str, author: str, pub_date: str, nationality: str) -> str:
    """Build canonical book folder/file slug: title[-[nat]author][-date]"""
    parts = [_sanitize_slug(title) or "book"]
    if author:
        nat_tag = f"[{nationality}]" if nationality else ""
        parts.append(_sanitize_slug(f"{nat_tag}{author}"))
    if pub_date:
        parts.append(_sanitize_slug(pub_date.replace("/", "-")))
    return "-".join(p for p in parts if p)


# ─────────────────────────────────────────────────────────────────────────────
# Job state management
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class JobState:
    status: str = "pending"      # pending | running | done | error | cancelled
    events: list[dict] = field(default_factory=list)
    output_path: Path | None = None
    notes_path: Path | None = None
    error: str | None = None
    events_file: Path | None = None
    start_time: float = field(default_factory=time.time)
    end_time: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, compare=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, compare=False, repr=False)

    def push(self, event: dict) -> None:
        with self._lock:
            self.events.append(event)
            if self.events_file:
                try:
                    with open(self.events_file, 'a', encoding='utf-8') as f:
                        f.write(json.dumps(event, ensure_ascii=False) + '\n')
                except OSError:
                    pass

    def snapshot(self) -> tuple[list[dict], str]:
        with self._lock:
            return list(self.events), self.status


jobs: dict[str, JobState] = {}
_executor = __import__("concurrent.futures", fromlist=["ThreadPoolExecutor"]).ThreadPoolExecutor(max_workers=4)


def _load_job_from_disk(job_id: str) -> JobState | None:
    events_file = _JOBS_DIR / f"{job_id}.jsonl"
    if not events_file.exists():
        return None

    state = JobState(events_file=events_file)
    try:
        with open(events_file, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                evt = json.loads(line)
                state.events.append(evt)
                t = evt.get('type')
                if t == 'done':
                    state.status = 'done'
                elif t == 'error':
                    state.status = 'error'
                elif t == 'meta':
                    if evt.get('output_path'):
                        state.output_path = Path(evt['output_path'])
                    if evt.get('notes_path'):
                        state.notes_path = Path(evt['notes_path'])
    except Exception:
        pass

    if state.status not in ('done', 'error'):
        interrupted = {"type": "error", "message": "服务已重启，任务被中断，请重新提交。"}
        state.events.append(interrupted)
        state.status = 'error'

    return state


# ─────────────────────────────────────────────────────────────────────────────
# API: Generate
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/generate")
async def api_generate(
    file:              UploadFile = File(...),
    llm_base_url:      str = Form(""),
    llm_model:         str = Form(""),
    llm_api_key:       str = Form(""),
    llm_protocol:      str = Form("openai"),
    tts_voice:         str = Form(""),
    tts_voice_b:       str = Form(""),       # podcast host_b voice
    skill:             str = Form("auto"),
    depth:             str = Form("standard"),
    duration_minutes:  int = Form(30),
    output_format:     str = Form("mp3"),
    output_type:       str = Form("audio"),  # audio | notes | both | podcast
    save_path:         str = Form(""),       # override save path
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXT:
        raise HTTPException(400, f"不支持的文件格式 {suffix!r}，支持: {', '.join(SUPPORTED_EXT)}")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(400, f"文件过大（{len(content) / 1024 / 1024:.1f} MB），上限 {MAX_FILE_SIZE_MB} MB")

    base_url = llm_base_url.strip() or os.getenv("BOOKVOICE_LLM_BASE_URL") or None
    model    = llm_model.strip()    or os.getenv("BOOKVOICE_LLM_MODEL")    or None
    api_key  = llm_api_key.strip()  or os.getenv("BOOKVOICE_LLM_API_KEY")  or None

    # Resolve output directory
    out_root = Path(save_path.strip()) if save_path.strip() else _get_save_path()
    out_root.mkdir(parents=True, exist_ok=True)

    original_filename = file.filename or f"book{suffix}"
    book_slug = _sanitize_slug(Path(original_filename).stem)
    book_dir  = out_root / book_slug
    book_dir.mkdir(parents=True, exist_ok=True)

    # Save original file
    source_copy = book_dir / f"{book_slug}-原始{suffix}"
    source_copy.write_bytes(content)
    input_path = source_copy

    # Output paths
    otype = output_type if output_type in ("audio", "notes", "both", "podcast", "deep_chapters") else "audio"
    fmt   = output_format if output_format in ("mp3", "m4a_chapters") else "mp3"
    ext   = ".m4a" if fmt == "m4a_chapters" else ".mp3"
    if otype in ("notes",):
        # notes-only: output_path points to a placeholder json
        audio_filename = f"{book_slug}-脚本.json"
    else:
        audio_filename = f"{book_slug}-音频{ext}"
    output_path = book_dir / audio_filename

    depth_val = depth if depth in ("overview", "standard", "custom", "deep", "deep_chapters") else "standard"
    duration_min: int | None = None
    if depth_val == "custom":
        duration_min = max(1, int(duration_minutes))

    voice   = tts_voice.strip()   or TTS_PROVIDERS["edge"].default_voice
    voice_b = tts_voice_b.strip() or "zh-CN-XiaoxiaoNeural"

    job_id = str(uuid.uuid4())
    events_file = _JOBS_DIR / f"{job_id}.jsonl"
    state = JobState(events_file=events_file)
    state.push({
        "type": "meta",
        "output_path": str(output_path),
        "book_slug": book_slug,
    })
    jobs[job_id] = state

    if llm_protocol == "anthropic":
        resolved_provider = "claude"
    else:
        resolved_provider = "custom"
        if not base_url:
            raise HTTPException(400, "OpenAI 兼容模式需要填写 API Base URL")

    request = PipelineRequest(
        input_path=input_path,
        output_path=output_path,
        skill=skill,
        depth=depth_val,
        duration_min=duration_min,
        no_tts=False,
        output_format=fmt,
        output_type=otype,   # type: ignore[arg-type]
        llm_provider=resolved_provider,
        llm_api_key=api_key,
        llm_base_url=base_url,
        llm_model=model,
        tts_provider="edge",
        tts_voice=voice,
        tts_api_key=None,
        podcast_voice_a=voice,
        podcast_voice_b=voice_b,
        cancel_event=state.cancel_event,
    )

    def _run_pipeline():
        state.status = "running"
        try:
            for evt in pipeline_mod.run(request):
                if isinstance(evt, PipelineResult):
                    state.output_path = evt.output_path
                    state.notes_path  = evt.notes_path
                    state.end_time    = time.time()
                    elapsed = state.end_time - state.start_time
                    book_title = evt.book.metadata.title if evt.book and evt.book.metadata else None
                    done_evt = {
                        "type": "done",
                        "job_id": job_id,
                        "elapsed_sec": round(elapsed, 1),
                        "elapsed_min": round(elapsed / 60, 2),
                        "book_title": book_title or book_slug,
                        "output_dir": str(request.output_path.parent),
                    }
                    if not request.no_tts and otype not in ("notes",):
                        done_evt["audio_url"] = f"/api/audio/{job_id}"
                    if evt.notes_path:
                        state.push({"type": "meta", "notes_path": str(evt.notes_path)})
                        done_evt["notes_url"] = f"/api/notes/{job_id}"
                    state.push(done_evt)
                    state.status = "done"
                    # Append to history
                    _append_history({
                        "id": job_id,
                        "filename": original_filename,
                        "book_slug": book_slug,
                        "book_title": book_title or book_slug,
                        "timestamp": datetime.now().isoformat(),
                        "status": "done",
                        "elapsed_sec": round(elapsed, 1),
                        "output_type": otype,
                        "audio_url": f"/api/audio/{job_id}" if otype != "notes" else None,
                        "notes_url": f"/api/notes/{job_id}" if otype in ("notes", "both") else None,
                    })
                    return
                state.push({
                    "type": "progress",
                    "layer": evt.layer,
                    "status": evt.status,
                    "detail": evt.detail or "",
                    "elapsed_sec": round(evt.elapsed_sec, 1),
                })
        except Exception as e:
            state.error = str(e)
            state.end_time = time.time()
            elapsed = state.end_time - state.start_time
            msg = str(e)
            if "取消" in msg or "cancel" in msg.lower():
                state.push({"type": "cancelled", "message": "任务已取消。"})
                state.status = "cancelled"
            else:
                state.push({"type": "error", "message": msg})
                state.status = "error"

    _executor.submit(_run_pipeline)
    return {"job_id": job_id}


# ─────────────────────────────────────────────────────────────────────────────
# API: SSE stream
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/stream/{job_id}")
async def api_stream(job_id: str):
    state = jobs.get(job_id)
    if state is None:
        state = _load_job_from_disk(job_id)
        if state is None:
            raise HTTPException(404, "Job 不存在")
        jobs[job_id] = state

    async def _sse_generator():
        sent = 0
        while True:
            events, status = state.snapshot()
            while sent < len(events):
                data = json.dumps(events[sent], ensure_ascii=False)
                yield f"data: {data}\n\n"
                sent += 1
            if status in ("done", "error", "cancelled"):
                if _once_mode:
                    asyncio.create_task(_schedule_shutdown(4.0))
                break
            await asyncio.sleep(0.2)

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ─────────────────────────────────────────────────────────────────────────────
# API: Cancel job
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/job/{job_id}/cancel")
async def api_cancel(job_id: str):
    state = jobs.get(job_id)
    if not state:
        raise HTTPException(404, "Job 不存在")
    state.cancel_event.set()
    return {"cancelled": True}


# ─────────────────────────────────────────────────────────────────────────────
# API: File downloads
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/audio/{job_id}")
async def api_audio(job_id: str):
    state = _resolve_job(job_id)
    if not state or not state.output_path or not state.output_path.exists():
        raise HTTPException(404, "音频文件不存在或尚未生成完毕")
    suffix = state.output_path.suffix
    media_types = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".json": "application/json"}
    media_type = media_types.get(suffix, "application/octet-stream")
    return FileResponse(str(state.output_path), media_type=media_type, filename=state.output_path.name)


@app.get("/api/notes/{job_id}")
async def api_notes(job_id: str):
    state = _resolve_job(job_id)
    if not state or not state.notes_path or not state.notes_path.exists():
        raise HTTPException(404, "笔记文件不存在或尚未生成完毕")
    return FileResponse(
        str(state.notes_path),
        media_type="text/markdown; charset=utf-8",
        filename=state.notes_path.name,
    )


def _resolve_job(job_id: str) -> JobState | None:
    state = jobs.get(job_id)
    if state is None:
        state = _load_job_from_disk(job_id)
        if state:
            jobs[job_id] = state
    return state


# ─────────────────────────────────────────────────────────────────────────────
# API: Parse preview (quick metadata without full pipeline)
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/parse-preview")
async def api_parse_preview(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXT:
        raise HTTPException(400, f"不支持格式 {suffix!r}")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(400, "文件过大")

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        from core.parser import parse
        book = parse(tmp_path)
        m = book.metadata
        # Try to extract nationality from uploaded filename [XX] pattern
        nat_match = re.search(r'\[([A-Z]{1,3})\]', file.filename or '')
        author_nationality = nat_match.group(1) if nat_match else (getattr(m, 'author_nationality', '') or '')
        return {
            "title":       m.title or Path(file.filename or "").stem,
            "author":      m.author or "",
            "word_count":  m.word_count,
            "chapter_count": len(book.chapters),
            "source_format": m.source_format or suffix.lstrip("."),
            "pub_date":    getattr(m, "pub_date", "") or "",
            "publisher":   getattr(m, "publisher", "") or "",
            "author_nationality": author_nationality,
            "preview_text": book.raw_text[:300].strip() if book.raw_text else "",
        }
    except Exception as e:
        return {"error": str(e), "title": Path(file.filename or "").stem, "word_count": 0}
    finally:
        tmp_path.unlink(missing_ok=True)


# ─────────────────────────────────────────────────────────────────────────────
# API: Fetch model list from LLM provider
# ─────────────────────────────────────────────────────────────────────────────

@app.post("/api/fetch-models")
async def api_fetch_models(payload: dict):
    base_url: str = payload.get("base_url", "").strip().rstrip("/")
    api_key:  str = payload.get("api_key",  "").strip()
    if not base_url:
        raise HTTPException(400, "需要提供 base_url")

    try:
        import httpx
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            resp = await client.get(f"{base_url}/models", headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        raise HTTPException(502, f"获取模型列表失败: {e}")

    # Normalise OpenAI-compat response
    models = []
    if isinstance(data, dict):
        items = data.get("data") or data.get("models") or []
        for item in items:
            if isinstance(item, dict):
                mid = item.get("id") or item.get("name") or ""
            else:
                mid = str(item)
            if mid:
                models.append(mid)
    elif isinstance(data, list):
        for item in data:
            mid = (item.get("id") or item.get("name") or "") if isinstance(item, dict) else str(item)
            if mid:
                models.append(mid)

    models.sort()
    return {"models": models}


# ─────────────────────────────────────────────────────────────────────────────
# API: TTS voices list
# ─────────────────────────────────────────────────────────────────────────────

_VOICE_LABELS: dict[str, str] = {
    "zh-CN-YunyangNeural":     "云扬 — 普通话 男 · 专业播报",
    "zh-CN-YunxiNeural":       "云希 — 普通话 男 · 阳光少年",
    "zh-CN-YunjianNeural":     "云健 — 普通话 男 · 浑厚成熟",
    "zh-CN-YunfengNeural":     "云枫 — 普通话 男 · 低沉磁性",
    "zh-CN-YunhaoNeural":      "云皓 — 普通话 男 · 亲和力",
    "zh-CN-YunjieNeural":      "云杰 — 普通话 男 · 活力",
    "zh-CN-YunzeNeural":       "云泽 — 普通话 男 · 稳重",
    "zh-CN-XiaoxiaoNeural":    "晓晓 — 普通话 女 · 温柔知性",
    "zh-CN-XiaoyiNeural":      "晓伊 — 普通话 女 · 活泼少女",
    "zh-CN-XiaochenNeural":    "晓辰 — 普通话 女 · 轻柔",
    "zh-CN-XiaohanNeural":     "晓涵 — 普通话 女 · 平和",
    "zh-CN-XiaomengNeural":    "晓梦 — 普通话 女 · 温暖",
    "zh-CN-XiaomoNeural":      "晓墨 — 普通话 女 · 悠扬",
    "zh-CN-XiaoqiuNeural":     "晓秋 — 普通话 女 · 成熟",
    "zh-CN-XiaorouNeural":     "晓柔 — 普通话 女 · 柔和",
    "zh-CN-XiaoruiNeural":     "晓睿 — 普通话 女 · 专业",
    "zh-CN-XiaoshuangNeural":  "晓双 — 普通话 女 · 童声",
    "zh-CN-XiaoxuanNeural":    "晓萱 — 普通话 女 · 大气",
    "zh-CN-XiaozhenNeural":    "晓甄 — 普通话 女 · 新闻",
    "zh-CN-XiuniuNeural":      "晓妞 — 普通话 女 · 元气",
    "zh-CN-liaoning-XiaobeiNeural": "晓北 — 东北话 女",
    "zh-CN-shaanxi-XiaoniNeural":   "晓妮 — 陕西话 女",
    "zh-TW-HsiaoChenNeural":   "曉臻 — 台湾普通话 女",
    "zh-TW-YunJheNeural":      "雲哲 — 台湾普通话 男",
    "zh-TW-HsiaoYuNeural":     "曉雨 — 台湾普通话 女 · 活泼",
    "zh-HK-HiuMaanNeural":     "曉曼 — 粤语 女",
    "zh-HK-WanLungNeural":     "雲龍 — 粤语 男",
    "zh-HK-HiuGaaiNeural":     "曉佳 — 粤语 女 · 年轻",
}

@app.get("/api/tts-voices")
async def api_tts_voices():
    voices = list(TTS_PROVIDERS["edge"].available_voices)
    result = []
    for v in voices:
        result.append({"id": v, "label": _VOICE_LABELS.get(v, v)})
    return {"voices": result}


# ─────────────────────────────────────────────────────────────────────────────
# API: Upload history
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/history")
async def api_get_history():
    return {"entries": _load_history()}


@app.delete("/api/history/{entry_id}")
async def api_delete_history(entry_id: str):
    entries = _load_history()
    entries = [e for e in entries if e.get("id") != entry_id]
    _save_history(entries)
    return {"deleted": True}


@app.delete("/api/history")
async def api_clear_history():
    _save_history([])
    return {"cleared": True}


# ─────────────────────────────────────────────────────────────────────────────
# API: Save path management
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/save-path")
async def api_get_save_path():
    prefs = _load_prefs()
    return {
        "path": prefs.get("save_path", ""),
        "default": str(_OUTPUT_DIR),
    }


@app.post("/api/save-path")
async def api_set_save_path(payload: dict):
    p = payload.get("path", "").strip()
    if p:
        resolved = Path(p)
        if not resolved.is_dir():
            try:
                resolved.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                raise HTTPException(400, f"无法创建目录: {e}")
    prefs = _load_prefs()
    prefs["save_path"] = p
    _save_prefs(prefs)
    return {"saved": True, "path": p}


@app.post("/api/folder-dialog")
async def api_folder_dialog():
    """Open OS folder picker dialog (only works when server runs on same machine as browser)."""
    try:
        import subprocess
        # Try PowerShell (Windows)
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description='选择 BookVoice 输出文件夹';"
            "$d.ShowNewFolderButton=$true;"
            "if($d.ShowDialog() -eq 'OK'){Write-Output $d.SelectedPath}"
        )
        result = subprocess.run(
            ["powershell", "-NonInteractive", "-Command", ps_script],
            capture_output=True, text=True, timeout=60,
        )
        path = result.stdout.strip()
        if path and Path(path).is_dir():
            return {"path": path}
        return {"path": ""}
    except Exception:
        # Fallback: try tkinter
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askdirectory(title="选择 BookVoice 输出文件夹")
            root.destroy()
            return {"path": path or ""}
        except Exception:
            return {"path": "", "error": "无法打开文件夹选择对话框"}


# ─────────────────────────────────────────────────────────────────────────────
# API: ENV status (which vars are pre-configured)
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/env-status")
async def api_env_status():
    return {
        "llm_base_url":  bool(os.getenv("BOOKVOICE_LLM_BASE_URL")),
        "llm_model":     bool(os.getenv("BOOKVOICE_LLM_MODEL")),
        "llm_api_key":   bool(os.getenv("BOOKVOICE_LLM_API_KEY")),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Static files + SPA root
# ─────────────────────────────────────────────────────────────────────────────

_STATIC_DIR = _ROOT / "static"
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    index = _STATIC_DIR / "index.html"
    if not index.exists():
        return HTMLResponse("<h1>静态文件未找到</h1>", status_code=500)
    return HTMLResponse(index.read_text(encoding="utf-8"))


# ─────────────────────────────────────────────────────────────────────────────
# CLI entry
# ─────────────────────────────────────────────────────────────────────────────

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="bookvoice-web", description="BookVoice Web Server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--once", action="store_true",
                   help="生成完成后自动关闭服务器（适合单次使用）")
    return p.parse_args(argv)


def main() -> None:
    global _server_ref, _once_mode

    args = parse_args()
    _once_mode = args.once

    if not args.no_browser:
        import webbrowser

        def _open():
            time.sleep(1.2)
            webbrowser.open(f"http://{args.host}:{args.port}")

        threading.Thread(target=_open, daemon=True).start()

    if args.once:
        config = uvicorn.Config(app, host=args.host, port=args.port, log_level="info")
        server = uvicorn.Server(config)
        _server_ref = server
        server.run()
    else:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
