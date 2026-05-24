"""BookVoice Gradio Web Dashboard。

非命令行用户的友好入口。复用 `core.pipeline.run` generator,UI 层只负责
参数收集、进度展示与错误友好提示。

用法:
    python web.py                  # 启动 → http://127.0.0.1:7860,自动开浏览器
    python web.py --port 7861      # 改端口
    python web.py --no-browser     # 不自动开浏览器
    python web.py --host 0.0.0.0   # 监听所有网卡(局域网访问)

启动时自动 `load_dotenv()`,API key 留空时回退 `.env`(决策 6)。
"""
from __future__ import annotations

import argparse
import os
import tempfile
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv

# 在 import core.* / gradio 之前加载 .env
load_dotenv(Path(__file__).parent / ".env")

import gradio as gr

from core import pipeline as pipeline_mod
from core.analyzer import AnalyzerError
from core.llm import PROVIDERS as LLM_PROVIDERS, LLMConfigError, LLMError
from core.parser import MinerUNotInstalledError, ParserError, UnsupportedFormatError
from core.pipeline import PipelineRequest, PipelineResult
from core.schemas import Script
from core.script_gen import ScriptGenError
from core.tts_engine import FFmpegNotFoundError, TTSError
from core.tts_providers import DEFAULT_PROVIDER, PROVIDERS as TTS_PROVIDERS

SUPPORTED_EXT: tuple[str, ...] = (".pdf", ".txt", ".md", ".markdown", ".docx")
SKILL_OPTIONS: tuple[str, ...] = (
    "auto",
    "storyteller",
    "analyst",
    "teacher",
    "philosopher",
    "narrator",
)
MAX_FILE_SIZE_MB: int = 100


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

def _script_to_dict(script: Script) -> dict:
    """Script dataclass → 普通 dict(供 gr.JSON 展示)。"""
    return asdict(script)


def _refresh_voices(provider_name: str) -> gr.Dropdown:
    """切换 TTS provider 时,刷新 voice 下拉的 choices + value(决策 4)。

    返回 `gr.Dropdown(...)` — Gradio 5.x 推荐用法:在事件回调里返回新
    构造的组件以替代原组件配置。
    """
    cfg = TTS_PROVIDERS[provider_name]
    return gr.Dropdown(
        choices=list(cfg.available_voices),
        value=cfg.default_voice,
    )


def _cosyvoice_key_missing(tts_provider: str, tts_api_key: str) -> bool:
    """CosyVoice 必须有 SILICONFLOW key — UI 留空 + env 也无 → True。"""
    if tts_provider != "cosyvoice":
        return False
    if (tts_api_key or "").strip():
        return False
    return not os.getenv("SILICONFLOW_API_KEY")


def generate(
    file: str | None,
    tts_provider: str,
    tts_voice: str,
    llm_provider: str,
    skill: str,
    duration_min: int,
    llm_api_key: str,
    tts_api_key: str,
    no_tts: bool,
    progress: gr.Progress = gr.Progress(),
) -> tuple[str | None, str | None, dict | None, str]:
    """Gradio submit handler。

    返回 4-tuple,顺序与 `build_ui()` 内 `submit_btn.click(outputs=...)` 对齐:
        (audio_path, file_download_path, script_dict, error_md)

    成功 + TTS:`(mp3, mp3, script_dict, "")`
    成功 + no_tts:`(None, json, script_dict, "")`
    失败:T9 / T10 在后续 task 补

    `progress` 由 Gradio 自动注入(决策 1 + 决策 8),消费 pipeline.run
    的 yield 逐层推进进度条。测试可直接给 progress=Mock() 覆盖默认。
    """
    # ---- 输入校验(EARS 5-6)----
    if file is None or file == "":
        return None, None, None, "❌ 请先上传文件"
    input_path = Path(file)
    if input_path.suffix.lower() not in SUPPORTED_EXT:
        return None, None, None, (
            f"❌ 暂不支持 {input_path.suffix!r},当前支持: "
            + ", ".join(SUPPORTED_EXT)
        )
    try:
        size_bytes = input_path.stat().st_size
    except OSError as e:
        return None, None, None, f"❌ 无法读取文件: {e}"
    if size_bytes > MAX_FILE_SIZE_MB * 1024 * 1024:
        return None, None, None, (
            f"❌ 文件过大({size_bytes / 1024 / 1024:.1f} MB),"
            f"上限 {MAX_FILE_SIZE_MB} MB"
        )

    # ---- TTS provider key 校验(EARS 10):CosyVoice 需 SILICONFLOW key ----
    if not no_tts and _cosyvoice_key_missing(tts_provider, tts_api_key):
        return None, None, None, (
            "❌ CosyVoice 需要 SiliconFlow API key,"
            "请在下方 'API keys' 折叠面板输入,或在 .env 中配置 SILICONFLOW_API_KEY"
        )

    # ---- 构造临时输出路径 ----
    tmp_dir = Path(tempfile.mkdtemp(prefix="bookvoice_web_"))
    suffix = ".script.json" if no_tts else ".mp3"
    output_path = tmp_dir / f"{input_path.stem}{suffix}"

    # ---- 构造 request(API key 留空 → None,回退 .env)----
    request = PipelineRequest(
        input_path=input_path,
        output_path=output_path,
        skill=skill,
        duration_min=int(duration_min),
        no_tts=bool(no_tts),
        llm_provider=llm_provider or None,
        llm_api_key=(llm_api_key or "").strip() or None,
        tts_provider=tts_provider or None,
        tts_voice=tts_voice or None,
        tts_api_key=(tts_api_key or "").strip() or None,
    )

    # ---- 跑 pipeline,逐层消费 event → 推进度条 ----
    LAYERS = ("parser", "analyzer", "router", "script_gen", "tts")
    final: PipelineResult | None = None
    try:
        for evt in pipeline_mod.run(request):
            if isinstance(evt, PipelineResult):
                final = evt
                break
            # PipelineEvent → progress(frac, desc)
            try:
                i = LAYERS.index(evt.layer)
            except ValueError:
                continue
            if evt.status == "start":
                frac = (i + 0.3) / len(LAYERS)
            elif evt.status == "skipped":
                frac = (i + 1.0) / len(LAYERS)
            else:  # "done"
                frac = (i + 1.0) / len(LAYERS)
            desc = f"[{i + 1}/5] {evt.layer.replace('_', ' ').title()}"
            if evt.status == "skipped":
                desc += "(跳过)"
            if evt.detail:
                desc += f" — {evt.detail}"
            progress(frac, desc=desc)
    except LLMConfigError as e:
        return None, None, None, f"❌ LLM 配置错误: {e}"
    except MinerUNotInstalledError as e:
        return None, None, None, (
            "❌ PDF 解析需要 mineru,请运行 `pip install \"mineru[pipeline]\"` "
            "(首次会下载 1-2 GB 模型)"
        )
    except UnsupportedFormatError as e:
        return None, None, None, f"❌ 解析失败: {e}"
    except ParserError as e:
        return None, None, None, f"❌ 解析失败: {e}"
    except AnalyzerError as e:
        return None, None, None, f"❌ 分析失败: {e}"
    except ScriptGenError as e:
        return None, None, None, f"❌ 脚本生成失败: {e}"
    except (TTSError, FFmpegNotFoundError) as e:
        # T10 在此扩展 fallback 下载;现先给基础友好提示
        fallback = output_path.with_suffix(".script.json")
        if fallback.exists():
            return None, str(fallback), None, (
                f"❌ TTS 失败: {e}<br/>📄 脚本已保存,可下载后单独合成"
            )
        return None, None, None, f"❌ TTS 失败: {e}"
    except LLMError as e:
        return None, None, None, f"❌ LLM 调用失败: {e}"

    assert final is not None, "pipeline.run 必须在终结时 yield PipelineResult"

    script_dict = _script_to_dict(final.script)
    if final.tts_skipped:
        # no_tts:无音频,只下载 JSON
        return None, str(final.output_path), script_dict, ""
    # 有 TTS:audio 播放 + 同一文件下载
    return str(final.output_path), str(final.output_path), script_dict, ""


# ---------------------------------------------------------------------------
# UI 构造
# ---------------------------------------------------------------------------

def build_ui() -> gr.Blocks:
    """构造 Gradio Blocks UI。T5 阶段只布局,不接 handler。"""
    default_tts_provider = DEFAULT_PROVIDER
    default_voices = list(TTS_PROVIDERS[default_tts_provider].available_voices)
    default_voice = TTS_PROVIDERS[default_tts_provider].default_voice
    default_llm_provider = os.getenv("BOOKVOICE_LLM_PROVIDER") or "deepseek"

    # 注意:Gradio 6.0 起 theme 参数从 Blocks() 移到 launch();暂不显式设 theme
    with gr.Blocks(title="BookVoice — 中文书籍 → 深度解读音频") as demo:
        gr.Markdown(
            "# BookVoice\n"
            "中文书籍(PDF / TXT / MD / DOCX,≤ 100 MB)→ 15-60 分钟深度解读音频"
        )

        with gr.Row():
            # ---------------- 左:输入与配置 ----------------
            with gr.Column(scale=1):
                file_in = gr.File(
                    label="上传书籍",
                    file_types=list(SUPPORTED_EXT),
                )

                tts_provider = gr.Dropdown(
                    label="TTS provider",
                    choices=sorted(TTS_PROVIDERS.keys()),
                    value=default_tts_provider,
                )
                tts_voice = gr.Dropdown(
                    label="TTS voice(切换 provider 时自动刷新)",
                    choices=default_voices,
                    value=default_voice,
                )
                llm_provider = gr.Dropdown(
                    label="LLM provider",
                    choices=sorted(LLM_PROVIDERS.keys()),
                    value=default_llm_provider,
                )
                skill = gr.Dropdown(
                    label="Skill(auto = 由 Style Router 自动选)",
                    choices=list(SKILL_OPTIONS),
                    value="auto",
                )
                duration = gr.Slider(
                    label="Duration(分钟)",
                    minimum=15,
                    maximum=60,
                    value=30,
                    step=5,
                )

                with gr.Accordion("API keys(留空 → 用 .env)", open=False):
                    llm_api_key = gr.Textbox(
                        label="LLM API key",
                        type="password",
                        placeholder="留空回退 .env 对应变量",
                    )
                    tts_api_key = gr.Textbox(
                        label="TTS API key(SiliconFlow,仅 CosyVoice 用)",
                        type="password",
                        placeholder="留空回退 SILICONFLOW_API_KEY",
                    )

                no_tts = gr.Checkbox(
                    label="只生成脚本(不合成音频)",
                    value=False,
                )

                submit_btn = gr.Button("开始生成", variant="primary")

            # ---------------- 右:结果 ----------------
            with gr.Column(scale=2):
                error_md = gr.Markdown("")
                audio_out = gr.Audio(label="试听", interactive=False)
                file_out = gr.File(label="下载")
                with gr.Accordion("Script JSON", open=False):
                    json_out = gr.JSON()

        # T7:切 TTS provider 时刷新 voice 下拉(决策 4)
        tts_provider.change(
            _refresh_voices,
            inputs=tts_provider,
            outputs=tts_voice,
        )

        # T8 加 progress / T9-T10 加错误处理与 fallback
        submit_btn.click(
            generate,
            inputs=[
                file_in,
                tts_provider,
                tts_voice,
                llm_provider,
                skill,
                duration,
                llm_api_key,
                tts_api_key,
                no_tts,
            ],
            outputs=[audio_out, file_out, json_out, error_md],
            show_progress="full",
        )

    return demo


# ---------------------------------------------------------------------------
# 启动
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="bookvoice-web",
        description="BookVoice Gradio Web Dashboard",
    )
    p.add_argument("--host", default="127.0.0.1", help="监听地址,默认 127.0.0.1")
    p.add_argument("--port", type=int, default=7860, help="监听端口,默认 7860")
    p.add_argument(
        "--no-browser",
        action="store_true",
        help="不自动打开浏览器",
    )
    return p.parse_args(argv)


def main() -> None:
    args = parse_args()
    demo = build_ui()
    # `.queue()` 是必须的:启用 SSE 通道,长任务(120-180s)不会被浏览器 keepalive 超时
    demo.queue().launch(
        server_name=args.host,
        server_port=args.port,
        inbrowser=not args.no_browser,
    )


if __name__ == "__main__":
    main()
