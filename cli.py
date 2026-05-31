"""BookVoice CLI 入口(thin shell)。

五层 Pipeline 端到端:
    Parser → Analyzer → Style Router → Script Generator → TTS

实际五层调用集中在 `core.pipeline.run` generator,本文件只负责:
    1. click 选项解析 + dotenv 加载
    2. 把参数装成 `PipelineRequest`
    3. 消费 `pipeline.run` 的 yield 流,逐层 rich console 渲染进度
    4. 把已知业务异常包成友好的 `click.ClickException`

用法:
    python cli.py -i book.pdf -o out.mp3
    python cli.py -i book.txt -o out.mp3 --skill analyst --duration 30
    python cli.py -i book.md  -o script.json --no-tts          # 只产脚本不合成
    python cli.py -i book.txt -o out.mp3 --provider custom     # 走中转站

LLM provider 默认读 BOOKVOICE_LLM_PROVIDER 环境变量(.env);
TTS provider 默认读 BOOKVOICE_TTS_PROVIDER 环境变量(fallback cosyvoice);
TTS voice 默认按 provider 自动选(edge: zh-CN-YunyangNeural;cosyvoice: FunAudioLLM/CosyVoice2-0.5B:alex)。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import click
from dotenv import load_dotenv
from rich.console import Console

# 在 import core.* 之前加载 .env
load_dotenv(Path(__file__).parent / ".env", override=True)

from core import pipeline
from core.analyzer import AnalyzerError
from core.llm import LLMConfigError, LLMError
from core.parser import ParserError
from core.pipeline import PipelineEvent, PipelineRequest, PipelineResult
from core.script_gen import ScriptGenError
from core.tts_engine import FFmpegNotFoundError, TTSError

console = Console()

SKILL_CHOICES = ("auto", "storyteller", "analyst", "teacher", "philosopher", "narrator")

_LAYER_LABELS: dict[str, str] = {
    "parser": "[1/5] Parser",
    "analyzer": "[2/5] Analyzer",
    "router": "[3/5] Style Router",
    "script_gen": "[4/5] Script Generator",
    "tts": "[5/5] TTS",
}


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--input", "-i", "input_path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="输入书籍文件 (PDF/TXT/DOCX/MD)",
)
@click.option(
    "--output", "-o", "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    required=True,
    help="输出音频路径 (.mp3),--no-tts 时为脚本 JSON 路径",
)
@click.option(
    "--skill",
    type=click.Choice(SKILL_CHOICES),
    default="auto",
    show_default=True,
    help="解读风格 (auto = 由 Style Router 自动选)",
)
@click.option(
    "--duration",
    type=click.IntRange(15, 60),
    default=30,
    show_default=True,
    help="目标音频时长 (分钟)",
)
@click.option(
    "--provider",
    default=None,
    help="LLM provider (deepseek/glm/claude/custom)。默认读 BOOKVOICE_LLM_PROVIDER 环境变量,再 fallback deepseek。",
)
@click.option(
    "--tts-provider",
    type=click.Choice(["cosyvoice", "edge"]),
    default=None,
    help="TTS provider。默认读 BOOKVOICE_TTS_PROVIDER 环境变量,再 fallback cosyvoice(无 SILICONFLOW_API_KEY 时自动 fallback edge)。",
)
@click.option(
    "--voice",
    default=None,
    help="TTS 声音 (留空 = 当前 provider 默认 voice;edge 默认 zh-CN-YunyangNeural,cosyvoice 默认 FunAudioLLM/CosyVoice2-0.5B:alex)",
)
@click.option(
    "--no-tts",
    is_flag=True,
    help="跳过 TTS 合成,只把 Script 输出为 JSON",
)
@click.version_option(version="0.1.0", prog_name="bookvoice")
def main(
    input_path: Path,
    output_path: Path,
    skill: str,
    duration: int,
    provider: str | None,
    tts_provider: str | None,
    voice: str | None,
    no_tts: bool,
) -> None:
    """BookVoice: 把书籍转成中文深度解读音频。"""
    resolved_provider = provider or os.getenv("BOOKVOICE_LLM_PROVIDER", "deepseek")
    resolved_tts_provider = (
        tts_provider or os.getenv("BOOKVOICE_TTS_PROVIDER") or "(默认: cosyvoice)"
    )

    console.print("[bold cyan]BookVoice[/bold cyan] [dim]v0.1.0[/dim]")
    console.print(f"  input        = {input_path}")
    console.print(f"  output       = {output_path}")
    console.print(f"  skill        = {skill}")
    console.print(f"  duration     = {duration} min")
    console.print(f"  provider     = {resolved_provider}")
    console.print(f"  tts-provider = {resolved_tts_provider}")
    console.print(
        f"  voice        = {voice or '(provider 默认)'}"
        f"{' (no-tts 跳过)' if no_tts else ''}"
    )
    console.print()

    request = PipelineRequest(
        input_path=input_path,
        output_path=output_path,
        skill=skill,
        duration_min=duration,
        no_tts=no_tts,
        llm_provider=resolved_provider,
        tts_provider=tts_provider,
        tts_voice=voice,
    )

    t0 = time.time()
    result: PipelineResult | None = None

    try:
        for evt in pipeline.run(request):
            if isinstance(evt, PipelineResult):
                result = evt
                continue
            _render_event(evt)
    except LLMConfigError as e:
        raise click.ClickException(f"LLM 配置错误: {e}") from e
    except ParserError as e:
        raise click.ClickException(f"解析失败: {e}") from e
    except AnalyzerError as e:
        raise click.ClickException(f"分析失败: {e}") from e
    except ScriptGenError as e:
        raise click.ClickException(f"脚本生成失败: {e}") from e
    except (TTSError, FFmpegNotFoundError) as e:
        # pipeline.run 在 raise 前已经把脚本写到 .script.json,这里只提示
        fallback = output_path.with_suffix(".script.json")
        if fallback.exists():
            console.print(
                f"[yellow]提示: 脚本已保存到 {fallback},可后续单独合成 TTS。[/yellow]"
            )
        raise click.ClickException(f"TTS 合成失败: {e}") from e
    except LLMError as e:
        raise click.ClickException(f"LLM 调用失败: {e}") from e
    except Exception as e:
        # SDK 原生异常(openai.APITimeoutError / RateLimitError 等)在 LLM 步骤
        # 重试耗尽后会冒到这里,给统一的友好提示。
        raise click.ClickException(
            f"LLM 调用失败({type(e).__name__}): {e}"
        ) from e

    # ---------------- 完成行 ----------------
    total = time.time() - t0
    console.print()
    if result is not None and result.tts_skipped:
        console.print(f"      脚本写入 {result.output_path}")
    elif result is not None and not result.tts_skipped:
        try:
            size_kb = result.output_path.stat().st_size / 1024
            console.print(f"      {result.output_path} ({size_kb:.0f} KB)")
        except OSError:
            pass
    console.print(f"[bold green]完成[/bold green],总耗时 {total:.1f}s")


# ---------------------------------------------------------------------------
# 进度渲染
# ---------------------------------------------------------------------------

def _render_event(evt: PipelineEvent) -> None:
    """把 PipelineEvent 渲染成 rich console 行,与 P1 输出格式对齐。

    - start:`{label}... `(不换行,接下一次 done 的耗时)
    - done :`{elapsed:.1f}s` + 紧跟一行 detail
    - skipped(只 TTS 用):`{label} [yellow]跳过(--no-tts)[/yellow]`
    """
    label = _LAYER_LABELS.get(evt.layer, evt.layer)
    if evt.status == "start":
        console.print(f"{label}...", end=" ")
    elif evt.status == "done":
        console.print(f"[green]{evt.elapsed_sec:.1f}s[/green]")
        if evt.detail:
            console.print(f"      {evt.detail}")
    elif evt.status == "skipped":
        console.print(f"{label} [yellow]跳过(--no-tts)[/yellow]")


if __name__ == "__main__":
    main()
