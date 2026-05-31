"""tests/test_web.py — FastAPI Web Server 测试。

使用 httpx TestClient，不启动真实 server。
pipeline.run 全 mock。
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from web import app
from core.pipeline import PipelineEvent, PipelineResult
from core.schemas import (
    BookAnalysis,
    BookMetadata,
    Chapter,
    ParsedBook,
    Script,
    ScriptSection,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("web._HISTORY_FILE", tmp_path / "test_history.json")
    monkeypatch.setattr("web._PREFS_FILE", tmp_path / "test_prefs.json")
    return TestClient(app)


@pytest.fixture
def sample_script(tmp_path) -> Script:
    return Script(
        skill_used="analyst",
        duration_target_min=30,
        sections=[
            ScriptSection(
                id=1, title="开场", text="正文" * 50, emotion="neutral",
                pause_before_ms=0, pause_after_ms=800, duration_estimate_sec=22.0,
            ),
        ],
        total_words=100,
        estimated_duration_sec=22.0,
    )


@pytest.fixture
def fake_mp3(tmp_path) -> Path:
    """写一个最小合法的假 MP3 用于测试 /api/audio。"""
    p = tmp_path / "out.mp3"
    p.write_bytes(b"\xff\xfb" + b"\x00" * 128)  # 伪造 MP3 header
    return p


def _make_events(script: Script, output_path: Path, layers=("parser", "analyzer", "router", "script_gen", "tts")):
    """生成一组 pipeline 事件序列（start/done × N 层 + PipelineResult）。"""
    from core.schemas import BookAnalysis, BookMetadata, Chapter, ParsedBook
    dummy_book = ParsedBook(
        metadata=BookMetadata(title="t", word_count=100),
        chapters=[Chapter(index=1, title="c", content="x", word_count=100)],
    )
    dummy_analysis = BookAnalysis(
        book_type="general", confidence=0.8, summary="s",
        core_themes=[], key_insights=[], quotes=[], key_chapters=[],
    )
    events = []
    for layer in layers:
        events.append(PipelineEvent(layer=layer, status="start"))
        events.append(PipelineEvent(layer=layer, status="done", detail=f"{layer} ok"))
    events.append(PipelineResult(
        book=dummy_book,
        analysis=dummy_analysis,
        skill_used="analyst",
        script=script,
        output_path=output_path,
        total_elapsed_sec=1.0,
        tts_skipped=False,
    ))
    return events


def _upload_file(client, content=b"this is a test book", filename="book.txt"):
    """POST /api/generate 并返回 response。"""
    return client.post(
        "/api/generate",
        data={
            "llm_base_url": "http://localhost/v1",
            "llm_model": "test-model",
            "llm_api_key": "sk-test",
            "skill": "auto",
            "duration_mode": "auto",
            "output_format": "mp3",
            "no_tts": False,
        },
        files={"file": (filename, io.BytesIO(content), "text/plain")},
    )


# ---------------------------------------------------------------------------
# 静态文件 / 首页
# ---------------------------------------------------------------------------

def test_index_page_returns_html(client):
    """GET / 应返回 index.html（HTML 内容）。"""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")
    assert "BookVoice" in resp.text


def test_static_css_served(client):
    """GET /static/style.css 应该正常返回。"""
    resp = client.get("/static/style.css")
    assert resp.status_code == 200
    assert "text/css" in resp.headers.get("content-type", "")


def test_static_js_served(client):
    resp = client.get("/static/app.js")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# POST /api/generate
# ---------------------------------------------------------------------------

def test_generate_returns_job_id(client, sample_script, fake_mp3):
    """POST /api/generate 成功时返回 job_id。"""
    with patch("core.pipeline.run", return_value=iter(_make_events(sample_script, fake_mp3))):
        resp = _upload_file(client)
    assert resp.status_code == 200
    data = resp.json()
    assert "job_id" in data
    assert data["job_id"]


def test_generate_rejects_unsupported_ext(client):
    resp = client.post(
        "/api/generate",
        data={"llm_base_url": "http://x/v1", "llm_model": "m", "llm_api_key": "k",
              "skill": "auto", "duration_mode": "auto", "output_format": "mp3", "no_tts": False},
        files={"file": ("book.xyz", io.BytesIO(b"x"), "text/plain")},
    )
    assert resp.status_code == 400
    assert "格式" in resp.json()["detail"]


def test_generate_rejects_too_large_file(client):
    big = b"x" * (501 * 1024 * 1024)  # 501 MB
    resp = client.post(
        "/api/generate",
        data={"llm_base_url": "http://x/v1", "llm_model": "m", "llm_api_key": "k",
              "skill": "auto", "duration_mode": "auto", "output_format": "mp3", "no_tts": False},
        files={"file": ("big.txt", io.BytesIO(big), "text/plain")},
    )
    assert resp.status_code == 400
    assert "大" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# GET /api/stream/{job_id}
# ---------------------------------------------------------------------------

def test_stream_unknown_job_returns_404(client):
    resp = client.get("/api/stream/nonexistent-job-id")
    assert resp.status_code == 404


def test_stream_events_contain_progress_and_done(client, sample_script, fake_mp3):
    """SSE 流应包含 progress 事件并以 done 结尾。"""
    with patch("core.pipeline.run", return_value=iter(_make_events(sample_script, fake_mp3))):
        resp = _upload_file(client)
    job_id = resp.json()["job_id"]

    # 等待 job 完成（TestClient 是同步的，pipeline 在线程中跑）
    import time
    for _ in range(50):
        from web import jobs
        if jobs.get(job_id) and jobs[job_id].status in ("done", "error"):
            break
        time.sleep(0.1)

    # 拉 SSE（TestClient 支持流式读取）
    with client.stream("GET", f"/api/stream/{job_id}") as r:
        assert r.status_code == 200
        lines = list(r.iter_lines())

    data_lines = [l for l in lines if l.startswith("data:")]
    events = [json.loads(l[5:].strip()) for l in data_lines]

    types = [e.get("type") for e in events]
    assert "progress" in types
    assert "done" in types


# ---------------------------------------------------------------------------
# GET /api/audio/{job_id}
# ---------------------------------------------------------------------------

def test_audio_unknown_job_returns_404(client):
    resp = client.get("/api/audio/no-such-job")
    assert resp.status_code == 404


def test_audio_returns_file(client, sample_script, fake_mp3):
    with patch("core.pipeline.run", return_value=iter(_make_events(sample_script, fake_mp3))):
        resp = _upload_file(client)
    job_id = resp.json()["job_id"]

    # 等 job 完成
    import time
    for _ in range(50):
        from web import jobs
        if jobs.get(job_id) and jobs[job_id].status == "done":
            break
        time.sleep(0.1)

    audio_resp = client.get(f"/api/audio/{job_id}")
    assert audio_resp.status_code == 200
    assert "audio" in audio_resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_pipeline_error_reflected_in_stream(client, sample_script, fake_mp3):
    """pipeline.run 抛异常时 SSE 流应包含 error 事件。"""
    def _fail():
        raise RuntimeError("LLM 炸了")
        yield  # make it a generator

    with patch("core.pipeline.run", side_effect=lambda req: _fail()):
        resp = _upload_file(client)
    job_id = resp.json()["job_id"]

    import time
    for _ in range(50):
        from web import jobs
        if jobs.get(job_id) and jobs[job_id].status == "error":
            break
        time.sleep(0.1)

    with client.stream("GET", f"/api/stream/{job_id}") as r:
        lines = list(r.iter_lines())

    data_lines = [l for l in lines if l.startswith("data:")]
    events = [json.loads(l[5:].strip()) for l in data_lines]
    types = [e.get("type") for e in events]
    assert "error" in types
