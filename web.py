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
from pathlib import Path

from dotenv import load_dotenv

# 在 import core.* / gradio 之前加载 .env
load_dotenv(Path(__file__).parent / ".env")

import gradio as gr

from core.llm import PROVIDERS as LLM_PROVIDERS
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

        # 占位:T6 接 submit_btn.click,T7 接 tts_provider.change,T8 加 progress
        # 这里保留组件引用,后续 task 直接挂事件
        _ = (
            file_in, tts_provider, tts_voice, llm_provider, skill, duration,
            llm_api_key, tts_api_key, no_tts, submit_btn,
            error_md, audio_out, file_out, json_out,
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
