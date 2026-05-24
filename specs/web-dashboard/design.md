# web-dashboard — Design

**Status**: Approved
**Based on**: requirements.md @ 2026-05-24(Approved)
**Created**: 2026-05-24
**Author**: Architect

---

## 1. 高层架构

把当前 `cli.py` 中的「五层调用 + 计时 + 错误包装」抽到 `core/pipeline.py`,Web 与 CLI 两个入口都调它,**业务逻辑 DRY,UI 仅做参数收集与展示**。

```
┌──────────────────────────────────────────────────────────────────────┐
│                              用户                                     │
└──────────────────────────────────────────────────────────────────────┘
        │                                                  │
        ▼                                                  ▼
┌────────────────────┐                          ┌────────────────────┐
│  python cli.py     │                          │  python web.py     │
│  (Click + Rich)    │                          │  (Gradio Blocks)   │
│  - 已存在,薄壳   │                          │  - 新增,~200 行  │
│  - load_dotenv     │                          │  - load_dotenv     │
│  - 收集 args       │                          │  - 收集 UI 输入   │
│  - 调 pipeline.run │                          │  - 调 pipeline.run │
└─────────┬──────────┘                          └─────────┬──────────┘
          │                                               │
          └─────────────────────┬─────────────────────────┘
                                ▼
          ┌────────────────────────────────────────────────┐
          │       core/pipeline.py::run(...)                │
          │       (新增,~80 行,五层调用的唯一发起点)     │
          │                                                │
          │  - 构造 LLM(provider=, api_key=, timeout=180)│
          │  - 依次跑 Layer 1-5,每层完成 yield 一个事件   │
          │  - 收集每层耗时与关键指标                       │
          │  - 统一异常类型(LLMConfigError / ParserError /│
          │    AnalyzerError / ScriptGenError / TTSError)│
          │  - **不**做 UI 渲染、不调 click.echo / console │
          └─────────────────────┬──────────────────────────┘
                                ▼
   ┌────────────────────────────────────────────────────────────────┐
   │                       五层 Pipeline(P1 已有,本 feature 0 改) │
   │  parser.parse → analyzer.analyze → style_router.route          │
   │   → script_gen.generate → tts_engine.synthesize               │
   └────────────────────────────────────────────────────────────────┘
```

### 关键不变量

- ✅ **AGENTS.md 5.1**:五层 Pipeline 顺序与边界零改动,本 feature 不动 `core/parser.py` / `analyzer.py` / `style_router.py` / `script_gen.py` / `tts_engine.py`
- ✅ **AGENTS.md 5.3**:`web.py` 不直接 import `anthropic` / `openai` / `edge_tts`,统一走 `core/llm.py` 与 `core/tts_engine.py`
- ✅ **requirements 边界 21**:CLI 现有 flag 与 console 输出**完全不变**;`cli.py` 仅做内部薄壳重构,所有 12 个现有 CLI 测试必须继续通过
- ✅ **requirements 边界 22**:复用现有 `core/` 接口,不在 Web 层重写五层 Pipeline 业务逻辑

---

## 2. 模块拆分

| 模块 | 状态 | 行数估算 | 职责 | 输入 | 输出 |
|---|---|---|---|---|---|
| `web.py` | **新增** | ~200 | Gradio Blocks UI + handler 函数,把 UI 控件值收成参数传给 `pipeline.run`,把 yield 出来的事件渲染成进度条 | UI 控件值(File 对象、provider 名、voice 名、api keys 等) | `gr.Audio` / `gr.File` / `gr.JSON` / `gr.Markdown` 错误提示 |
| `core/pipeline.py` | **新增** | ~80 | 五层调用的 generator 函数,逐层执行并 yield 进度事件 | `PipelineRequest` dataclass | `Iterator[PipelineEvent]`,最终 yield `PipelineResult` |
| `core/tts_providers/__init__.py` | **微改 +5-8 行** | — | 给 `TTSProviderConfig` 加 `available_voices: tuple[str, ...]` 字段,Edge 列 5 个常用中文 voice,CosyVoice 列 8 个预置音色(`alex` 等) | — | — |
| `cli.py` | **微改** | -30 行(简化) | 收集 click 参数 → 构造 `PipelineRequest` → 调 `pipeline.run` → 把 yield 出来的事件渲染成 rich console 输出 | argv | stdout / 退出码 |
| `tests/test_pipeline.py` | **新增** | ~120 | mock 五层入口,验证 `pipeline.run` 调用顺序、yield 事件类型、异常透传 | — | pytest 报告 |
| `tests/test_web.py` | **新增** | ~150 | mock `pipeline.run`,验证 Gradio handler 的参数收集、错误展示、TTS 失败旁路、--no-tts 形态 | — | pytest 报告 |
| `tests/test_cli.py` | **更新** | 0 净增 | P1 现有 12 个测试中,把五层 patch 改为 patch `pipeline.run`;断言不变 | — | pytest 报告 |
| `requirements.txt` | **微改 +1 行** | — | 加 `gradio>=5,<6` | — | — |
| `.env.example` | **微改 +1 行** | — | 注释一行说明 Web UI 可填 API key,留空回退 env | — | — |
| `README.md` | **微改** | +20 行 | 新增 "Web UI" 章节,`python web.py` 用法 | — | — |

### 新增数据类(`core/pipeline.py`)

```python
# core/pipeline.py
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from core.schemas import BookAnalysis, ParsedBook, Script

PipelineLayer = Literal["parser", "analyzer", "router", "script_gen", "tts"]
PipelineStatus = Literal["start", "done", "skipped"]


@dataclass(frozen=True)
class PipelineRequest:
    """五层调用的统一参数包。UI / CLI 都构造这个对象传给 run()。"""
    input_path: Path
    output_path: Path
    skill: str = "auto"           # "auto" 或 5 种 SkillName
    duration_min: int = 30        # 15-60
    no_tts: bool = False

    # LLM 配置
    llm_provider: str = "deepseek"
    llm_api_key: str | None = None  # None = 用 env;非 None = 显式覆盖

    # TTS 配置
    tts_provider: str | None = None  # None = 用 env 或默认
    tts_voice: str | None = None     # None = provider 默认
    tts_api_key: str | None = None   # 显式覆盖 SILICONFLOW_API_KEY


@dataclass(frozen=True)
class PipelineEvent:
    """单个 yield 事件,UI / CLI 据此渲染进度。"""
    layer: PipelineLayer
    status: PipelineStatus
    elapsed_sec: float = 0.0       # 该层耗时(status=done 时填)
    # 关键指标(status=done 时填一两个,UI 可展示):
    detail: str = ""               # 如 "title=深度工作, chapters=3, words=352"


@dataclass(frozen=True)
class PipelineResult:
    """最终结果。run() 在最后一个 yield 之后 return(generator return = StopIteration.value)。

    备选:把它包装成 PipelineEvent(layer="done")也行,但单独类型更清晰。
    """
    book: ParsedBook
    analysis: BookAnalysis
    skill_used: str
    script: Script
    output_path: Path              # 若 no_tts → 写入的 .json 路径;否则 .mp3 路径
    total_elapsed_sec: float
    tts_skipped: bool = False
    # TTS 失败时,Script 已保存到 .script.json 旁路,这里记下路径
    script_fallback_path: Path | None = None
```

---

## 3. 关键接口

### 3.1 `core/pipeline.run` — generator 形态

```python
from typing import Iterator

def run(request: PipelineRequest) -> Iterator[PipelineEvent | PipelineResult]:
    """串联五层 Pipeline,逐层 yield 事件,最后 yield 一个 PipelineResult。

    UI / CLI 消费者写法(等价):
        for evt in pipeline.run(req):
            if isinstance(evt, PipelineResult):
                final = evt
                break
            else:
                # evt 是 PipelineEvent,渲染进度
                ...

    异常透传(不在 pipeline 层捕获,由调用方包装为 UI / CLI 友好错误):
        - LLMConfigError(LLM 初始化失败)
        - ParserError(含 UnsupportedFormatError / MinerUNotInstalledError)
        - AnalyzerError
        - ScriptGenError
        - TTSError / TTSConfigError / FFmpegNotFoundError
        - LLMError(LLM 调用失败)

    内部执行顺序(全部同步阻塞,适合 Gradio sync generator):
        1. yield PipelineEvent("parser", "start")
           book = parser.parse(input_path)
           yield PipelineEvent("parser", "done", elapsed, detail=...)

        2. yield PipelineEvent("analyzer", "start")
           构造 LLM(provider=llm_provider, api_key=llm_api_key, timeout_sec=180)
           analysis = analyzer.analyze(book, llm=llm)
           yield PipelineEvent("analyzer", "done", ...)

        3. yield PipelineEvent("router", "start")
           skill = request.skill if request.skill != "auto" else style_router.route(analysis)
           yield PipelineEvent("router", "done", elapsed, detail=f"skill={skill}")

        4. yield PipelineEvent("script_gen", "start")
           script = script_gen.generate(analysis, book.metadata, skill, duration_min, llm=llm)
           yield PipelineEvent("script_gen", "done", ...)

        5. if request.no_tts:
              把 script 写入 output_path(JSON)
              yield PipelineEvent("tts", "skipped")
           else:
              yield PipelineEvent("tts", "start")
              try:
                  tts_engine.synthesize(script, output_path,
                                        provider=tts_provider,
                                        voice=tts_voice,
                                        api_key=tts_api_key)
              except (TTSError, FFmpegNotFoundError) as e:
                  # 把脚本旁路保存,再 re-raise(让上层包装显示)
                  fallback = output_path.with_suffix(".script.json")
                  _write_script_json(script, fallback)
                  raise  # 调用方捕获后从异常对象拿不到 fallback 路径,所以…
              yield PipelineEvent("tts", "done", ...)

        6. yield PipelineResult(book=book, analysis=analysis, skill_used=skill,
                                script=script, output_path=output_path,
                                total_elapsed_sec=time.time() - t0,
                                tts_skipped=request.no_tts,
                                script_fallback_path=None)  # 成功路径
    """
```

> **TTS 失败的旁路保存怎么把路径传给上层?** 见决策 5(自定义异常 `TTSWithFallback` 携带 fallback path,或者改用「先保存 fallback 再 raise」+ 让上层在 `except` 块里自己推导路径)。设计选「上层根据 output_path.with_suffix 推导」,**0 新异常类型**,与 cli.py 现状一致。

### 3.2 `web.py` Gradio handler

```python
# web.py(精简骨架)
import os
import tempfile
from pathlib import Path

import gradio as gr
from dotenv import load_dotenv

load_dotenv()  # 启动时加载 .env(决策 6)

from core.pipeline import PipelineEvent, PipelineRequest, PipelineResult, run as pipeline_run
from core.llm import PROVIDERS as LLM_PROVIDERS
from core.tts_providers import PROVIDERS as TTS_PROVIDERS


def generate(
    file: gr.utils.NamedString | None,        # gr.File 上传(file path-like)
    tts_provider: str,
    tts_voice: str,
    llm_provider: str,
    skill: str,
    duration_min: int,
    llm_api_key: str,                          # type=password,留空字符串则当 None
    tts_api_key: str,
    no_tts: bool,
    progress: gr.Progress = gr.Progress(),
) -> tuple[str | None, str | None, dict | None, str]:
    """Gradio handler。返回 4-tuple → 4 个 output 组件。

    Returns:
        - audio_path: str | None    -> gr.Audio 播放器(no_tts/失败 → None)
        - download_path: str | None -> gr.File 下载(MP3 或 script.json)
        - script_json: dict | None  -> gr.JSON 折叠面板(始终展示成功的 script)
        - error_md: str             -> gr.Markdown 错误提示("" = 无错)
    """
    # ---- 输入校验 ----
    if file is None:
        return None, None, None, "❌ 请先上传文件"
    input_path = Path(file.name)
    if input_path.suffix.lower() not in (".pdf", ".txt", ".md", ".markdown", ".docx"):
        return None, None, None, f"❌ 暂不支持 {input_path.suffix},当前支持 .pdf / .txt / .md / .docx"
    if input_path.stat().st_size > 100 * 1024 * 1024:
        return None, None, None, "❌ 文件过大(> 100 MB),请压缩或拆分"

    # ---- 构造临时输出路径 ----
    tmp_dir = Path(tempfile.mkdtemp(prefix="bookvoice_web_"))
    suffix = ".json" if no_tts else ".mp3"
    output_path = tmp_dir / f"{input_path.stem}{suffix}"

    # ---- 构造 request ----
    request = PipelineRequest(
        input_path=input_path,
        output_path=output_path,
        skill=skill,
        duration_min=duration_min,
        no_tts=no_tts,
        llm_provider=llm_provider,
        llm_api_key=llm_api_key.strip() or None,
        tts_provider=tts_provider if tts_provider else None,
        tts_voice=tts_voice if tts_voice else None,
        tts_api_key=tts_api_key.strip() or None,
    )

    # ---- 跑 pipeline,逐层更新 progress ----
    LAYERS = ["parser", "analyzer", "router", "script_gen", "tts"]
    final: PipelineResult | None = None
    try:
        for evt in pipeline_run(request):
            if isinstance(evt, PipelineResult):
                final = evt
                break
            # 进度估算:layer 序号 / 5,start 算 (i+0.3)/5, done 算 (i+1)/5
            i = LAYERS.index(evt.layer)
            frac = (i + (0.3 if evt.status == "start" else 1.0)) / len(LAYERS)
            desc = f"[{i+1}/5] {evt.layer.replace('_', ' ').title()}"
            if evt.detail:
                desc += f" — {evt.detail}"
            progress(frac, desc=desc)

    except _UserFacingExceptions() as e:    # 见决策 4 的异常列表
        # TTS 失败时,fallback 路径已被 pipeline 写好
        if isinstance(e, (TTSError, FFmpegNotFoundError)):
            fallback = output_path.with_suffix(".script.json")
            if fallback.exists():
                return None, str(fallback), None, f"❌ TTS 失败: {e}<br/>📄 脚本已保存,可下载后单独合成"
        return None, None, None, f"❌ {type(e).__name__}: {e}"

    # ---- 成功路径 ----
    assert final is not None
    script_dict = _script_to_dict(final.script)
    if final.tts_skipped:
        return None, str(final.output_path), script_dict, ""   # JSON 下载
    return str(final.output_path), str(final.output_path), script_dict, ""  # MP3 播放 + 下载


def build_ui() -> gr.Blocks:
    """构造 Gradio Blocks。EARS 7-9 / 15-16 的控件都在此组装。"""
    with gr.Blocks(title="BookVoice", theme=gr.themes.Soft()) as demo:
        gr.Markdown("# BookVoice — 把书籍转成中文深度解读音频")

        with gr.Row():
            with gr.Column(scale=1):
                file_in = gr.File(label="上传书籍",
                                  file_types=[".pdf", ".txt", ".md", ".markdown", ".docx"])
                tts_provider = gr.Dropdown(
                    choices=list(TTS_PROVIDERS.keys()),
                    value="cosyvoice",
                    label="TTS provider",
                )
                tts_voice = gr.Dropdown(
                    choices=list(TTS_PROVIDERS["cosyvoice"].available_voices),
                    value=TTS_PROVIDERS["cosyvoice"].default_voice,
                    label="TTS voice(切 provider 时自动刷新)",
                )
                llm_provider = gr.Dropdown(
                    choices=list(LLM_PROVIDERS.keys()),
                    value=os.getenv("BOOKVOICE_LLM_PROVIDER", "deepseek"),
                    label="LLM provider",
                )
                skill = gr.Dropdown(
                    choices=["auto", "storyteller", "analyst", "teacher", "philosopher", "narrator"],
                    value="auto",
                    label="Skill",
                )
                duration = gr.Slider(15, 60, value=30, step=5, label="Duration (min)")
                with gr.Accordion("API keys(留空则用 .env)", open=False):
                    llm_api_key = gr.Textbox(type="password", label="LLM API key")
                    tts_api_key = gr.Textbox(type="password", label="TTS API key (SiliconFlow)")
                no_tts = gr.Checkbox(value=False, label="只生成脚本(不合成音频)")
                submit_btn = gr.Button("开始生成", variant="primary")

            with gr.Column(scale=2):
                error_md = gr.Markdown("")
                audio_out = gr.Audio(label="试听", interactive=False)
                file_out = gr.File(label="下载")
                with gr.Accordion("Script JSON", open=False):
                    json_out = gr.JSON()

        # 联动:切 TTS provider 时刷新 voice 下拉
        def _refresh_voices(provider_name: str):
            cfg = TTS_PROVIDERS[provider_name]
            return gr.Dropdown(
                choices=list(cfg.available_voices),
                value=cfg.default_voice,
            )
        tts_provider.change(_refresh_voices, inputs=tts_provider, outputs=tts_voice)

        submit_btn.click(
            generate,
            inputs=[file_in, tts_provider, tts_voice, llm_provider, skill, duration,
                    llm_api_key, tts_api_key, no_tts],
            outputs=[audio_out, file_out, json_out, error_md],
            show_progress="full",
        )
    return demo


def main():
    import click   # 复用 cli.py 已用的 click 解析启动参数
    @click.command()
    @click.option("--host", default="127.0.0.1")
    @click.option("--port", default=7860, type=int)
    @click.option("--no-browser", is_flag=True)
    def _main(host, port, no_browser):
        demo = build_ui()
        demo.queue()    # 必须,启用 SSE 通道,长任务不超时(见 WebSearch 调研)
        demo.launch(server_name=host, server_port=port, inbrowser=not no_browser)
    _main()


if __name__ == "__main__":
    main()
```

### 3.3 `core/tts_providers/__init__.py` 微改

```python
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
    # 新增字段(决策 4)
    available_voices: tuple[str, ...] = ()


PROVIDERS: dict[str, TTSProviderConfig] = {
    "edge": TTSProviderConfig(
        # ... 原字段
        default_voice="zh-CN-YunyangNeural",
        available_voices=(
            "zh-CN-YunyangNeural",     # 沉稳男声(默认)
            "zh-CN-XiaoxiaoNeural",    # 温柔女声
            "zh-CN-YunxiNeural",       # 阳光男声
            "zh-CN-YunjianNeural",     # 沉稳男声 - 严肃
            "zh-CN-XiaoyiNeural",      # 温柔女声 - 活泼
        ),
        # ...
    ),
    "cosyvoice": TTSProviderConfig(
        # ... 原字段
        default_voice="FunAudioLLM/CosyVoice2-0.5B:alex",
        available_voices=(
            "FunAudioLLM/CosyVoice2-0.5B:alex",     # 沉稳男声(默认)
            "FunAudioLLM/CosyVoice2-0.5B:anna",     # 自然女声
            "FunAudioLLM/CosyVoice2-0.5B:bella",    # 温暖女声
            "FunAudioLLM/CosyVoice2-0.5B:benjamin", # 低沉男声
            "FunAudioLLM/CosyVoice2-0.5B:charles",  # 磁性男声
            "FunAudioLLM/CosyVoice2-0.5B:claire",   # 温柔女声
            "FunAudioLLM/CosyVoice2-0.5B:david",    # 稳重男声
            "FunAudioLLM/CosyVoice2-0.5B:diana",    # 知性女声
        ),
        # ...
    ),
}
```

**兼容性**:`available_voices` 用 `tuple = ()` 默认值,旧测试与代码若不读这个字段零影响;P2-TTS-1 已通过的 25+ 测试不受影响。

---

## 4. 数据流

### 4.1 主流程序列图(成功路径,带 TTS)

```
浏览器                Gradio (web.py)             pipeline.run            五层 Layer
   │                       │                          │                         │
   │  POST /predict        │                          │                         │
   │  (multipart 含文件)  │                          │                         │
   │ ────────────────────▶│                          │                         │
   │                       │  生成 PipelineRequest    │                         │
   │                       │ ──────────────────────▶│                         │
   │                       │                          │  parser.parse()         │
   │                       │                          │ ──────────────────────▶│
   │   SSE: progress       │                          │ ◀──────────────────────│
   │   "[1/5] Parser"      │ ◀── yield PipelineEvent("parser","done") ─────────│
   │ ◀── update bar ─────│                          │                         │
   │                       │                          │  LLM 构造 + analyze()   │
   │   SSE: progress       │                          │ ──────────────────────▶│
   │   "[2/5] Analyzer"    │                          │ ◀──────────────────────│
   │ ◀── update bar ─────│ ◀── yield Event("analyzer","done") ────────────────│
   │                       │                          │  ... 同理 router / gen │
   │   SSE: progress       │                          │                         │
   │   "[5/5] TTS"         │                          │  tts.synthesize()       │
   │ ◀── update bar ─────│                          │ ──────────────────────▶│
   │                       │                          │ ◀──── output.mp3 ──────│
   │                       │ ◀── yield PipelineResult ─                        │
   │                       │  渲染:                  │                         │
   │   SSE: 完成,4 个值   │   audio_out = mp3 path  │                         │
   │ ◀── 4 outputs ──────│   file_out  = mp3 path  │                         │
   │                       │   json_out  = script    │                         │
   │                       │   error_md  = ""        │                         │
```

### 4.2 TTS 失败的序列图(EARS 20)

```
   pipeline.run 第 5 层抛 TTSError(段 25 网络重试耗尽)
       │
       │  catch 之前先把 script 写到 output_path.with_suffix(".script.json")
       │  注意:由 pipeline.run 自己写,不要让上层猜路径(见决策 5 子选项 B)
       │
       ▼
   raise TTSError(...)
       │
       ▼
   web.py generate() 捕获 TTSError:
       fallback = output_path.with_suffix(".script.json")  # 推导,与 cli.py 一致
       if fallback.exists():
           return (None, str(fallback), None, "❌ TTS 失败: ...\n📄 脚本已保存可下载")
       else:
           return (None, None, None, "❌ TTS 失败: ...")
       │
       ▼
   浏览器:audio 区空,download 区给 .script.json,error_md 红字
```

### 4.3 cli.py 重构后行为对照

| 行为 | P1 cli.py 内部 | 本 feature 后 cli.py 内部 | 对外可见 |
|---|---|---|---|
| 串联五层 | 五个 `_run_step` 嵌套 lambda | `for evt in pipeline.run(request)` 循环渲染 | **完全相同** |
| 计时 | `_run_step` 内 `time.time()` | `evt.elapsed_sec` 直接渲染 | 输出格式相同 |
| 错误包装 | 每层 try/except 包 `click.ClickException` | 循环外 try/except,根据异常类型决定文案 | **完全相同**(错误类型与文案保持) |
| TTS 失败旁路 | `output_path.with_suffix(".script.json")` | 由 pipeline 写;cli.py 在 except 内打提示 | 完全相同 |
| `--no-tts` | 跳过 Layer 5,自己 `_write_script_json` | `request.no_tts=True`,pipeline 自己写 JSON | 完全相同 |

**回归保证**:P1 12 个 CLI 测试需要继续过(模块内 patch 点从 `core.analyzer.analyze` 改为 `core.pipeline.run`,但每个 test 的最外层断言 — 退出码、stdout 关键字、文件存在 — 不变)。

---

## 5. 关键决策(回答 requirements 7 个开放问题)

### 决策 1:Gradio progress 用 sync generator + `gr.Progress` 注入(开放问题 Q1)

- **做什么**:`pipeline.run` 定义为同步 generator,`yield PipelineEvent` 每层完成事件;`web.py` 的 handler 是普通同步函数,用 `progress: gr.Progress = gr.Progress()` 参数注入,for 循环消费 yield 时调用 `progress(frac, desc=...)`
- **理由**(对应 requirements Q1 的三个候选):
  - 候选 A(线程 + 轮询):需要状态字典 + 锁,代码复杂度翻倍,线程异常处理棘手
  - **候选 B(generator):Python 原生、零额外抽象、Gradio 5.x 官方推荐(WebSearch 已确认)、sync generator + `gr.Progress` 是稳定路径(async + Progress 历史上有 bug,issue #5560)**
  - 候选 C(不做 progress):用户体验差,长任务(120s+)易让用户以为卡死
- **关键参考**:Gradio 5.x changelog 显示 `gr.Progress` API 在 5.x 持续稳定(#11285 / #11400 等),`.queue()` 启用后用 SSE 不会被浏览器 keepalive 超时(见 [Gradio Streaming Outputs](https://www.gradio.app/guides/streaming-outputs)
- **代价**:cli.py 改为循环消费 generator(比原 `_run_step` 略冗长 ~10 行),但行为 0 退化

### 决策 2:抽 `core/pipeline.py`,cli.py 改薄壳(开放问题 Q2)

- **做什么**:`cli.py` 内 5 个 `_run_step` lambda 抽到 `core/pipeline.py::run(request)`,作为 generator。`cli.py` 改为 `for evt in pipeline.run(req): ...` 渲染 rich console。
- **理由**:
  - **DRY**:Web 与 CLI 共用一份"五层 + LLM 构造 + 错误类型"代码,改动一次两边生效;不抽则 Web 必须 copy-paste 一份,违反 AGENTS.md 边界 22
  - **CLI 行为零变化**:requirements 边界 21 说"不改 cli.py",**这里把"不改"严格理解为"对外行为 + flag 不变",内部重构是允许且必要的**。所有 12 个 CLI 测试不改断言;mock 点从 `core.analyzer.analyze` 改为 `core.pipeline.run` 即可
  - **错误处理统一**:LLM 配置错 / Parser / Analyzer / ScriptGen / TTS 五种异常的语义边界全部在 pipeline 层定义,UI 与 CLI 都按统一类型分支;未来再加 Layer 6 时只动 pipeline.py
- **代价**:`cli.py` 减 ~30 行,`core/pipeline.py` 加 ~80 行,**净增 ~50 行 + 1 个数据类**(可接受)
- **回归风险**:cli.py 重构有破坏 P1 12 个测试的风险 — 缓解:**T1 任务必须先让 12 个 CLI 测试 + 新 8 个 pipeline 测试全绿,再开始写 web.py**

### 决策 3:API key 用显式参数注入,不动 `os.environ`(开放问题 Q3)

- **做什么**:UI 上用户输入的 LLM key 通过 `LLM(api_key=...)` 显式传;TTS key 通过 `synthesize(..., api_key=...)` 显式传(P2-TTS-1 T6a 已加 `api_key=` 参数)。**绝不写 `os.environ[...]`**。
- **理由**:
  - 线程安全:Gradio queue 是单线程消费但未来扩展到多任务时 env 污染会跨任务,显式参数零隐患
  - **已确认现有 API 支持**:`core/llm.py::LLM.__init__` 参数 `api_key=` 已实现;`core/tts_engine.py::synthesize` 参数 `api_key=` 已实现(P2-TTS-1)
  - **0 副作用**:UI 关闭 / 任务完成后,key 不残留在进程环境
  - **留空回退 env**:`request.llm_api_key = None` 时,LLM 内部 `_resolve_api_key` 自动读 `os.getenv(cfg.api_key_env)`,与 CLI 行为一致(EARS 7 最后一句)
- **代价**:无;P2-TTS-1 时已经留好接口

### 决策 4:扩展 `TTSProviderConfig.available_voices` 列具体 voice(开放问题 Q4)

- **做什么**:`core/tts_providers/__init__.py::TTSProviderConfig` 加 `available_voices: tuple[str, ...] = ()` 字段
  - Edge 列 5 个常用中文 voice:`zh-CN-YunyangNeural`(默认沉稳男)/ `XiaoxiaoNeural`(温柔女)/ `YunxiNeural`(阳光男)/ `YunjianNeural`(严肃男)/ `XiaoyiNeural`(活泼女)
  - CosyVoice 列 SiliconFlow 8 个预置:`alex`(默认)/ `anna` / `bella` / `benjamin` / `charles` / `claire` / `david` / `diana`,全部加 `FunAudioLLM/CosyVoice2-0.5B:` 前缀
- **理由**:
  - 候选 A(扩展 PROVIDERS 表):配置数据集中、CLI `--help` 与 Web 下拉共享一份数据、Edge 选项是事实(微软文档列出几百个,本次精挑 5 个)、CosyVoice 选项官方文档定义(8 个,固定数量)
  - 候选 B(只展示 default_voice 一项):违反 user story 2 的"横向对比",且 EARS 7 明确要求 voice 是"下拉"而非"只读"
  - 候选 C(文本输入框):用户错填风险大(`zh-cn-yunyang-neural` 大小写 / 横线写错都会让 SDK 失败),且不能利用现有 voice 调研
- **兼容性**:加字段不减字段,P2-TTS-1 的 25+ 测试不受影响(新字段有默认值)。default_voice 字段保留(用于 voice 下拉初始选中值,以及 CLI `--voice` 默认逻辑)
- **未来扩展**:豆包 / Qwen3-TTS 接入时各自填自己的 `available_voices` 列表;UI 不用改

### 决策 5:`--no-tts` 是配置面板复选框,TTS 失败旁路由 pipeline 自己写(开放问题 Q5)

- **做什么**:
  - "只生成脚本"是配置面板里的 `gr.Checkbox`,与 EARS 16 一致,默认不勾
  - **TTS 失败旁路**:`pipeline.run` 在调用 `tts_engine.synthesize` 之前,把 script 序列化为 dict 准备好;失败时**先写 fallback `output_path.with_suffix(".script.json")`,再 raise**。UI / CLI 上层只用 `output_path.with_suffix` 推导路径即可。
- **理由**:
  - 复选框对用户最直观(对比"TTS 失败才出现 script.json 下载"路径,后者需要用户失败一次才发现还能选)
  - Fallback 路径由 pipeline 自己写而非异常携带:0 新异常类型;cli.py 与 web.py 都用同样的 `with_suffix` 推导;符合 cli.py 现状行为
- **代价**:成功路径里也要把 script 序列化两次(一次给 fallback 准备 dict,但因为失败才写盘,实际成功路径只多一次 dict 构造,可忽略)

### 决策 6:`web.py` 顶部 `load_dotenv()`,与 cli.py 对齐(开放问题 Q6)

- **做什么**:`web.py` 文件顶部 `from dotenv import load_dotenv; load_dotenv()`,跟 cli.py 第 29 行一致
- **理由**:用户期望两个入口"行为对齐",CLI 自动读 `.env`,Web 也必须读;否则用户启动 web.py 后发现"为啥 .env 没生效"
- **代价**:启动稍慢几毫秒(读 .env 文件 IO),忽略

### 决策 7:不加 `pyproject.toml` console_scripts(开放问题 Q7)

- **做什么**:MVP 阶段不在 pyproject.toml 加 `bookvoice-web = web:main`,用户用 `python web.py` 启动
- **理由**:
  - 当前项目 `cli.py` 也没有 console_scripts,保持一致
  - 加 console_scripts 要求项目以 package 形式安装(`pip install -e .` 或上 PyPI),BookVoice 当前以 git clone 用法分发
  - 真要发包(Phase 3)时一起加 `bookvoice` 与 `bookvoice-web` 两个 entry point
- **代价**:无

### 决策 8(本 design 内补):Gradio 启动 `.queue()` 强制开启

- **做什么**:`demo.launch()` 之前必须 `demo.queue()`,启用 SSE 长连接
- **理由**:本 feature 是长任务场景(120-180s),不开 queue 会被浏览器 POST keepalive 超时(常见 1 分钟),用户看到"网络错误"。开 queue 后用 SSE,无超时
- **依据**:WebSearch 引用 Gradio [Sharing Your App](https://www.gradio.app/guides/sharing-your-app) 与 Streaming Outputs guide 均明确"long-running task 必须 queue"

---

## 6. 技术栈

- **语言**: Python 3.12(与项目主版本一致)
- **新依赖**:
  - **`gradio>=5,<6`** — Apache-2.0 ✅ — UI 框架
    - 间接拉入:`fastapi` ~0.115 / `starlette` / `uvicorn` / `pydantic` v2 / `python-multipart`(全部 MIT/BSD/Apache,license 干净)
    - 大小:首次 install 约 60-80 MB(含 wheel),运行时内存基线约 200 MB(Gradio 自身,与项目 < 4GB 约束兼容)
    - 锁版本 `<6`:Gradio 6.x 已发布(2026 年初),5.x 是稳定 LTS,本 feature 不冒险用 6.x
- **复用已有**(零变更):`click` / `rich` / `python-dotenv` / `anthropic` / `openai` / `edge-tts` / `pydub` / `tenacity` / `httpx`
- **运行时**:`ffmpeg`(系统,P1 已要求)

**License 复核**:✅ 全部满足 AGENTS.md 6 节(MIT / Apache / BSD),无 AGPL / GPL 传染。Edge-TTS GPL-3 客户端例外见 ADR 0005。

---

## 7. 测试策略

### 7.1 单元测试(全 mock,不依赖真实 API)

#### `tests/test_pipeline.py`(新增,~120 行,~8 个测试)

mock 五层模块的入口函数,验证 `pipeline.run` 的串联与 yield 行为:

| # | 测试名 | 验证什么 |
|---|---|---|
| 1 | `test_run_yields_five_layer_events_then_result` | mock 五层都返回 stub,断言依次 yield parser/analyzer/router/script_gen/tts 各 1 次 done 事件 + 最后 1 个 PipelineResult |
| 2 | `test_run_with_no_tts_skips_layer5_and_writes_json` | `request.no_tts=True` 时,layer 5 yield "skipped" 不调 `tts.synthesize`,output_path 落 JSON |
| 3 | `test_run_with_explicit_skill_skips_router_decision` | `request.skill="philosopher"` 时,Layer 3 yield 但 `style_router.route` 不被调用,skill_used="philosopher" |
| 4 | `test_run_with_skill_auto_calls_router` | `request.skill="auto"` 时,`style_router.route` 被调用 |
| 5 | `test_run_propagates_parser_error` | mock parser 抛 `ParserError`,断言 `pipeline.run` 透传(不被吞) |
| 6 | `test_run_propagates_llm_config_error` | mock `LLM.__init__` 抛 `LLMConfigError`,透传 |
| 7 | `test_run_tts_failure_writes_script_fallback_then_raises` | mock tts 抛 `TTSError`,断言 fallback path 存在文件 + 异常透传 |
| 8 | `test_run_passes_api_keys_to_llm_and_tts` | 验证 `request.llm_api_key="xxx"` 透传给 `LLM(api_key=...)`,`request.tts_api_key="yyy"` 透传给 `synthesize(api_key=...)` |

#### `tests/test_web.py`(新增,~150 行,~10 个测试)

mock `core.pipeline.run`,验证 handler 函数的输入校验、错误展示、output 4-tuple:

| # | 测试名 | 验证什么 |
|---|---|---|
| 1 | `test_generate_rejects_missing_file` | file=None → 返回错误提示,无音频 |
| 2 | `test_generate_rejects_unsupported_format` | 上传 .epub → 错误提示含 "暂不支持" |
| 3 | `test_generate_rejects_oversized_file` | mock 100MB+ 文件 → 错误提示 |
| 4 | `test_generate_happy_path_with_tts` | mock pipeline yield 5 个 event + PipelineResult,断言返回 (mp3_path, mp3_path, script_dict, "") |
| 5 | `test_generate_no_tts_returns_json_path_no_audio` | no_tts=True → audio=None, file=json_path |
| 6 | `test_generate_llm_config_error_shows_friendly_message` | mock pipeline 抛 `LLMConfigError` → error_md 含中文错误信息,不含 traceback |
| 7 | `test_generate_tts_error_returns_fallback_path` | mock pipeline 抛 `TTSError` + fallback 文件已存在 → 返回 (None, fallback_path, None, "❌ TTS 失败 ...") |
| 8 | `test_generate_progress_callback_called_per_layer` | mock progress,断言 5 次以上(start+done)被调用 |
| 9 | `test_generate_passes_api_keys_strip_empty_to_none` | API key 输入 "  " 或 "" → 传给 PipelineRequest 是 None |
| 10 | `test_refresh_voices_updates_dropdown_choices` | 调用 `_refresh_voices("edge")` → 返回 5 个 Edge voice |

#### `tests/test_cli.py`(更新,12 个现有测试)

- 把所有 `mock.patch("core.analyzer.analyze")` 等改为 `mock.patch("core.pipeline.run")`(返回一个 mock generator)
- 断言保持:CLI 退出码 / stdout 关键字 / 文件存在
- 新增 1 个回归测试:`test_cli_uses_pipeline_run_not_layer_direct`(断言 cli.py 不直接 import `analyze` 等)— 可选,加分

### 7.2 集成测试(UI 自动化,**留 P3,本 feature 不强制**)

- Gradio 提供 `gr.Interface.test_predict()` / `gr.Client` 可做 headless 集成,但 P1/P2 都没做过 UI 自动化基础设施
- 本 feature 收尾时**手动跑 5 个核心场景**(见 7.3),写到 acceptance.md 让用户对照验收

### 7.3 端到端(手动验收)

| # | 场景 | 期望 |
|---|---|---|
| 1 | `python web.py` 启动,浏览器打开,上传 demo_book.txt,默认配置点击生成 | 进度条 5 层逐渐推进,~120s 后出 MP3 播放器 |
| 2 | 切 TTS provider 到 edge | voice 下拉刷新为 5 个 Edge voice,默认 YunyangNeural |
| 3 | 勾选 "只生成脚本",生成 | 无音频区,有 script.json 下载,JSON 折叠面板展开有 sections |
| 4 | LLM provider 选 custom,清空 .env 里的 BASE_URL,运行 | 红字错误"LLM 配置错误: ..." |
| 5 | 上传 .epub | 红字 "暂不支持 .epub,当前支持..." |
| 6 | CLI 回归:`python cli.py -i tests/fixtures/demo_book.txt -o out.mp3 --no-tts --duration 15` | 与 P1 行为完全一致 |

---

## 8. 已知风险

### 风险 1:Gradio 5.x → 6.x 升级 break

- **现象**:Gradio 6.0 已发布,5.x 是 LTS。锁 `<6` 可避免自动升级,但开发者环境若手动 `pip install -U` 可能踩坑
- **缓解**:`requirements.txt` 严格 `gradio>=5,<6`;P2-WEB 完成后写 CI 锁版本测试

### 风险 2:Gradio sync generator + 长任务(>3 分钟)与浏览器超时

- **现象**:不调 `demo.queue()` 时,Gradio 用 POST 而非 SSE,浏览器 60s 后超时;本 feature 任务可能 120-180s
- **缓解**:决策 8 强制 `.queue()`;手动验收场景 1 确认
- **次要缓解**:在 UI 上提示"长书可能 3-5 分钟,请耐心等候"

### 风险 3:用户上传 100MB PDF + MinerU 解析阻塞 UI / OOM

- **现象**:MinerU 解析 100MB PDF 可能 5-10 分钟 + 占用 2-4GB 内存,触发用户机器 swap / 浏览器超时
- **缓解**:
  - EARS 6 已校验 100MB 上限(本 feature 实现)
  - UI 提示"PDF 解析需要 MinerU,首次运行需联网下载 ~1-2GB 模型"
  - 进度条会在 [1/5] Parser 阶段停留较久,用户可以从描述看出在干什么
  - **长期**:Phase 3 加任务队列 + 进度细到 MinerU 内部页码,本 feature 不做

### 风险 4:cli.py 重构 P1 12 个测试回归

- **现象**:cli.py 内部从 5 个 `_run_step` 改为 `for evt in pipeline.run`,patch 点变化可能让既有测试断
- **缓解**:
  - T1 任务先抽 pipeline + 改 cli + 跑 12 个测试全绿,再动其他
  - patch 点从 `core.analyzer.analyze` 等改为 `core.pipeline.run`,返回 mock generator;断言只看 stdout 与退出码,不深入实现
  - tester 在 T1 完成后必须跑 `pytest tests/test_cli.py -v` 报告 12/12 绿

### 风险 5:API key 显式传参在某些 SDK 路径上未生效

- **现象**:`LLM(api_key="xxx")` 已确认覆盖 env(P1-4 已测);`synthesize(api_key="yyy")` 也已确认(P2-TTS-1)。但 UI 上"留空 → None → 回退 env"的边界要测
- **缓解**:test_web.py 测 9 显式覆盖"空字符串 / 仅空格 → None";test_pipeline.py 测 8 验证 api_key 透传

### 风险 6:Voice 跨 provider 不可移植造成用户困惑

- **现象**:用户在 UI 上把 TTS provider 从 cosyvoice 切到 edge,voice 自动刷新成 Edge voice — 这是 EARS 8 要求的行为。但如果用户预期"切了 provider 但 voice 还是我刚才选的 cosyvoice voice",会觉得反直觉
- **缓解**:
  - voice 下拉旁加 helper 文字 "切换 provider 时,voice 会自动刷新到该 provider 的可用列表"
  - 决策 4 加足够多的 voice 选项,用户不至于"无的选"
  - 接受不可移植性是 P2-TTS-1 ADR 0007 已决,本 feature 不推翻

### 风险 7:Gradio Audio 组件对长 MP3(15-60 分钟)的内嵌播放

- **现象**:`gr.Audio(type="filepath")` 给的是文件路径,Gradio 前端用 HTML5 `<audio>` 标签播放,理论无大小限制。但浏览器内嵌播放体验对 60 分钟 MP3 可能慢启动
- **缓解**:
  - 同时提供 `gr.File` 下载,用户可下载到本地播放器
  - Phase 3 考虑分段流式播放 / streaming MP3

---

## 9. 不在本 design 范围

明确**不做**(scope creep 防火墙,与 requirements 边界一致):

- ❌ **偏好持久化**(`.bookvoice/preferences.json`)— 留 Phase 2 独立 feature
- ❌ **API key 安全存储 / keyring** — 留 Phase 2
- ❌ **历史记录浏览 / 重跑 / 多任务队列** — 留 Phase 3
- ❌ **Gradio Share / HuggingFace Spaces 部署** — 留 Phase 3
- ❌ **用户认证 / 多账号** — 永不做(单机工具定位)
- ❌ **改 Layer 1-5 任何模块**(只新增 `core/pipeline.py` + 微改 `tts_providers/__init__.py`)
- ❌ **单段试听 / voice sample preview**(留 Phase 2)
- ❌ **emotion → SSML 映射 / 背景音乐 / 字幕** — 留 Phase 3
- ❌ **Streamlit / Flask / React** 等其他 UI 栈
- ❌ **UI 集成自动化测试**(Gradio Client 模拟点击)— 留 Phase 3,本 feature 只做 handler 函数级 mock 测试

---

## 10. 关联资料

- **requirements.md**:`specs/web-dashboard/requirements.md`
- **同构 design 参考**:`specs/tts-multi-provider/design.md`
- **同构 ADR 参考**:`decisions/0007-tts-multi-provider.md`
- **ADR 0008**(本 feature 配套):`decisions/0008-gradio-web-ui.md`
- **现有 CLI**:`cli.py`(本 feature 内部重构对象)
- **LLM 抽象层**:`core/llm.py`(PROVIDERS 表 + `api_key=` 参数支持已就绪)
- **TTS 抽象层**:`core/tts_providers/__init__.py`(PROVIDERS 表 + 本 feature 加 `available_voices`)
- **Gradio 5.x docs**:
  - Progress: https://www.gradio.app/docs/gradio/progress
  - Progress Bars guide: https://www.gradio.app/guides/progress-bars
  - Streaming Outputs: https://www.gradio.app/guides/streaming-outputs
  - Sharing Your App(queue 与 SSE): https://www.gradio.app/guides/sharing-your-app
