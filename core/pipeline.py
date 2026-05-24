"""core/pipeline.py — 五层 Pipeline 的唯一发起点。

CLI(`cli.py`)与 Web(`web.py`)都消费本模块的 generator,UI 层只负责
参数收集与展示,业务逻辑 DRY。

事件顺序:parser → analyzer → router → script_gen → tts(或 skipped)
每层 yield 两次:`(layer, "start")` 与 `(layer, "done", elapsed, detail)`。
generator 终结时 yield 一次 `PipelineResult`。

异常契约(不在本模块捕获,**全部透传**给调用方):
    - LLMConfigError           (LLM 初始化失败)
    - ParserError              (含 UnsupportedFormatError / MinerUNotInstalledError)
    - AnalyzerError
    - ScriptGenError
    - LLMError                 (LLM 调用失败)
    - TTSError / TTSConfigError / FFmpegNotFoundError
        ↳ 注意:TTS 异常在 raise **之前**,
          会先把脚本旁路落盘到 `output_path.with_suffix(".script.json")`,
          调用方可用 `with_suffix` 推导路径取回(与 cli.py P1 行为一致)。

本模块**不**做 UI 渲染、不调 `print` / `click.echo` / `rich.console`。
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator, Literal

from core.analyzer import analyze
from core.llm import LLM
from core.parser import parse
from core.schemas import BookAnalysis, ParsedBook, Script
from core.script_gen import generate as script_generate
from core.style_router import route
from core.tts_engine import synthesize
from core.tts_providers.base import FFmpegNotFoundError, TTSError

PipelineLayer = Literal["parser", "analyzer", "router", "script_gen", "tts"]
PipelineStatus = Literal["start", "done", "skipped"]


# ---------------------------------------------------------------------------
# 数据类(全部 frozen,与 schemas.py 风格一致)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PipelineRequest:
    """五层调用的统一参数包。UI / CLI 都构造该对象传给 `run()`。"""

    input_path: Path
    output_path: Path
    skill: str = "auto"             # "auto" 或 5 种 SkillName
    duration_min: int = 30          # 15-60
    no_tts: bool = False

    # LLM 配置
    llm_provider: str | None = None      # None → 走 env BOOKVOICE_LLM_PROVIDER 或内置默认
    llm_api_key: str | None = None       # None → 用 env;非 None → 显式覆盖

    # TTS 配置
    tts_provider: str | None = None      # None → 走 env BOOKVOICE_TTS_PROVIDER 或默认
    tts_voice: str | None = None         # None → provider 默认
    tts_api_key: str | None = None       # None → 用 env(SILICONFLOW_API_KEY)


@dataclass(frozen=True)
class PipelineEvent:
    """单层执行事件,UI / CLI 据此渲染进度。"""

    layer: PipelineLayer
    status: PipelineStatus
    elapsed_sec: float = 0.0        # status="done" 时填,start/skipped 留 0.0
    detail: str = ""                # 关键指标摘要(可空)


@dataclass(frozen=True)
class PipelineResult:
    """generator 终止前 yield 一次,描述全流程结果。"""

    book: ParsedBook
    analysis: BookAnalysis
    skill_used: str
    script: Script
    output_path: Path               # no_tts → JSON 路径;否则 → MP3 路径
    total_elapsed_sec: float
    tts_skipped: bool = False
    # TTS 失败时,调用方可通过 `output_path.with_suffix(".script.json")` 推导;
    # 成功路径保持 None。
    script_fallback_path: Path | None = None


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def run(request: PipelineRequest) -> Iterator[PipelineEvent | PipelineResult]:
    """串联五层 Pipeline,逐层 yield 事件,最后 yield 一个 `PipelineResult`。

    消费者写法:

        for evt in pipeline.run(req):
            if isinstance(evt, PipelineResult):
                final = evt
                break
            # 否则 evt 是 PipelineEvent,渲染进度

    各层异常按本模块顶部 docstring 透传;TTS 失败时先写 fallback 再 raise。
    """
    t0 = time.time()

    # ---------------- Layer 1: Parser ----------------
    yield PipelineEvent("parser", "start")
    t = time.time()
    book = parse(request.input_path)
    yield PipelineEvent(
        "parser",
        "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"title={book.metadata.title!r} chapters={len(book.chapters)} "
            f"words={book.metadata.word_count}"
        ),
    )

    # ---------------- LLM 构造(Analyzer + ScriptGen 共用) ----------------
    # timeout 加大到 180s:LLM 生成 15-60 分钟脚本需要 4000+ tokens 输出,
    # 经中转站 / 国产 API 时常常 >60s(默认值)。
    llm_kwargs: dict = {"timeout_sec": 180.0}
    if request.llm_provider is not None:
        llm_kwargs["provider"] = request.llm_provider
    if request.llm_api_key is not None:
        llm_kwargs["api_key"] = request.llm_api_key
    llm = LLM(**llm_kwargs)

    # ---------------- Layer 2: Analyzer ----------------
    yield PipelineEvent("analyzer", "start")
    t = time.time()
    analysis = analyze(book, llm=llm)
    yield PipelineEvent(
        "analyzer",
        "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"book_type={analysis.book_type} conf={analysis.confidence:.2f} "
            f"themes={len(analysis.core_themes)} insights={len(analysis.key_insights)}"
        ),
    )

    # ---------------- Layer 3: Style Router ----------------
    yield PipelineEvent("router", "start")
    t = time.time()
    skill_used: str
    if request.skill != "auto":
        skill_used = request.skill
    else:
        skill_used = route(analysis)
    yield PipelineEvent(
        "router", "done", elapsed_sec=time.time() - t, detail=f"skill={skill_used}"
    )

    # ---------------- Layer 4: Script Generator ----------------
    yield PipelineEvent("script_gen", "start")
    t = time.time()
    script = script_generate(
        analysis, book.metadata, skill_used, request.duration_min, llm=llm
    )
    yield PipelineEvent(
        "script_gen",
        "done",
        elapsed_sec=time.time() - t,
        detail=(
            f"sections={len(script.sections)} words={script.total_words} "
            f"est={script.estimated_duration_sec / 60:.1f}min"
        ),
    )

    # ---------------- Layer 5: TTS(可选) ----------------
    if request.no_tts:
        _write_script_json(script, request.output_path)
        yield PipelineEvent("tts", "skipped", detail="--no-tts")
    else:
        yield PipelineEvent("tts", "start")
        t = time.time()
        try:
            synthesize(
                script,
                request.output_path,
                provider=request.tts_provider,
                voice=request.tts_voice,
                api_key=request.tts_api_key,
            )
        except (TTSError, FFmpegNotFoundError):
            # 先把脚本写到旁路 `.script.json`,再透传异常 —
            # 上层(CLI / Web)用 `output_path.with_suffix(".script.json")` 推导
            fallback = request.output_path.with_suffix(".script.json")
            _write_script_json(script, fallback)
            raise
        size_kb = (
            request.output_path.stat().st_size / 1024
            if request.output_path.exists()
            else 0.0
        )
        yield PipelineEvent(
            "tts", "done", elapsed_sec=time.time() - t, detail=f"{size_kb:.0f}KB"
        )

    # ---------------- 终结 ----------------
    yield PipelineResult(
        book=book,
        analysis=analysis,
        skill_used=skill_used,
        script=script,
        output_path=request.output_path,
        total_elapsed_sec=time.time() - t0,
        tts_skipped=request.no_tts,
        script_fallback_path=None,
    )


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

def _write_script_json(script: Script, path: Path) -> None:
    """把 Script 序列化为 JSON 落盘,与 cli.py P1 行为一致。

    `dataclasses.asdict` 会递归把 `Script` 与其 `sections: list[ScriptSection]`
    全展开为普通 dict,中文用 `ensure_ascii=False` 保留。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(script)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
