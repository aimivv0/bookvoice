"""BookVoice CLI 入口。

五层 Pipeline 端到端:
    Parser → Analyzer → Style Router → Script Generator → TTS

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

import json
import os
import sys
import time
from pathlib import Path

import click
from dotenv import load_dotenv
from rich.console import Console

# 在 import core.* 之前加载 .env
load_dotenv(Path(__file__).parent / ".env")

from core.analyzer import AnalyzerError, analyze
from core.llm import LLM, LLMConfigError, LLMError
from core.parser import ParserError, parse
from core.schemas import BookAnalysis, ParsedBook, Script
from core.script_gen import ScriptGenError, generate as script_generate
from core.style_router import route
from core.tts_engine import FFmpegNotFoundError, TTSError, synthesize

console = Console()

SKILL_CHOICES = ("auto", "storyteller", "analyst", "teacher", "philosopher", "narrator")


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

    # ---------------- 准备 LLM ----------------
    # timeout 加大到 180s:LLM 生成 15-60 分钟脚本需要 4000+ tokens 输出,
    # 经中转站 / 国产 API 时常常 >60s(默认值)。
    try:
        llm = LLM(provider=resolved_provider, timeout_sec=180.0)
    except LLMConfigError as e:
        raise click.ClickException(f"LLM 配置错误: {e}") from e

    t0 = time.time()

    # ---------------- Layer 1: Parser ----------------
    book = _run_step(
        "[1/5] Parser",
        lambda: _do_parse(input_path),
        on_error=(ParserError, "解析失败"),
    )
    console.print(
        f"      title={book.metadata.title!r}, author={book.metadata.author!r}, "
        f"chapters={len(book.chapters)}, words={book.metadata.word_count}"
    )

    # ---------------- Layer 2: Analyzer ----------------
    analysis = _run_step(
        "[2/5] Analyzer",
        lambda: analyze(book, llm=llm),
        on_error=(AnalyzerError, "分析失败"),
        on_llm_error=True,
    )
    console.print(
        f"      book_type={analysis.book_type} (conf={analysis.confidence:.2f}), "
        f"themes={len(analysis.core_themes)}, insights={len(analysis.key_insights)}"
    )

    # ---------------- Layer 3: Style Router ----------------
    skill_name = _run_step(
        "[3/5] Style Router",
        lambda: _do_route(analysis, skill),
        on_error=(Exception, "路由失败"),
    )
    console.print(f"      skill = {skill_name}")

    # ---------------- Layer 4: Script Generator ----------------
    script = _run_step(
        "[4/5] Script Generator",
        lambda: script_generate(analysis, book.metadata, skill_name, duration, llm=llm),
        on_error=(ScriptGenError, "脚本生成失败"),
        on_llm_error=True,
    )
    console.print(
        f"      sections={len(script.sections)}, words={script.total_words}, "
        f"est={script.estimated_duration_sec / 60:.1f} min"
    )

    # ---------------- Layer 5: TTS (可选跳过) ----------------
    if no_tts:
        console.print("[5/5] TTS [yellow]跳过(--no-tts)[/yellow]")
        _write_script_json(script, output_path)
        console.print(f"      脚本写入 {output_path}")
    else:
        try:
            _run_step(
                "[5/5] TTS",
                lambda: synthesize(
                    script, output_path, provider=tts_provider, voice=voice
                ),
                on_error=(TTSError, "TTS 合成失败"),
            )
            size_kb = output_path.stat().st_size / 1024
            console.print(f"      {output_path} ({size_kb:.0f} KB)")
        except click.ClickException:
            # TTS 失败时,把脚本旁路保存,方便用户后续单独合成
            fallback = output_path.with_suffix(".script.json")
            _write_script_json(script, fallback)
            console.print(
                f"[yellow]提示: 脚本已保存到 {fallback},可后续单独合成 TTS。[/yellow]"
            )
            raise

    total = time.time() - t0
    console.print()
    console.print(f"[bold green]完成[/bold green],总耗时 {total:.1f}s")


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

def _run_step(label: str, fn, *, on_error: tuple, on_llm_error: bool = False):
    """统一执行 + 计时 + 错误包装。"""
    exc_type, msg = on_error
    console.print(f"{label}...", end=" ")
    t = time.time()
    try:
        result = fn()
    except FFmpegNotFoundError as e:
        console.print("[red]失败[/red]")
        raise click.ClickException(str(e)) from e
    except LLMError as e:
        console.print("[red]失败[/red]")
        if on_llm_error:
            raise click.ClickException(f"LLM 调用失败: {e}") from e
        raise
    except exc_type as e:
        console.print("[red]失败[/red]")
        raise click.ClickException(f"{msg}: {e}") from e
    except Exception as e:
        # SDK 原生异常(openai.APITimeoutError / RateLimitError 等)在 LLM 步骤
        # 重试耗尽后会抛到这里;给友好提示。
        if on_llm_error:
            console.print("[red]失败[/red]")
            raise click.ClickException(
                f"LLM 调用失败({type(e).__name__}): {e}"
            ) from e
        raise
    console.print(f"[green]{time.time() - t:.1f}s[/green]")
    return result


def _do_parse(input_path: Path) -> ParsedBook:
    return parse(input_path)


def _do_route(analysis: BookAnalysis, skill: str):
    if skill == "auto":
        return route(analysis)
    return skill  # 用户显式指定的 skill


def _write_script_json(script: Script, path: Path) -> None:
    """把 Script 序列化为 JSON,便于复用或调试。"""
    data = {
        "skill_used": script.skill_used,
        "duration_target_min": script.duration_target_min,
        "total_words": script.total_words,
        "estimated_duration_sec": script.estimated_duration_sec,
        "sections": [
            {
                "id": s.id,
                "title": s.title,
                "text": s.text,
                "emotion": s.emotion,
                "pause_before_ms": s.pause_before_ms,
                "pause_after_ms": s.pause_after_ms,
                "duration_estimate_sec": s.duration_estimate_sec,
            }
            for s in script.sections
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
