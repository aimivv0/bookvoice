"""BookVoice CLI 入口。

P1-1 阶段提供命令行骨架。完整 pipeline 由 P1-3 ~ P1-8 接入。

用法:
    bookvoice --input book.pdf --output out.mp3
    bookvoice -i book.pdf -o out.mp3 --skill analyst --duration 30
"""
from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console

console = Console()

SKILL_CHOICES = ("auto", "storyteller", "analyst", "teacher", "philosopher", "narrator")


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--input", "-i", "input_path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=False,
    help="输入书籍文件 (PDF/TXT/DOCX/MD)",
)
@click.option(
    "--output", "-o", "output_path",
    type=click.Path(dir_okay=False, path_type=Path),
    required=False,
    help="输出音频路径 (.mp3)",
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
    "--config", "config_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default="config.yaml",
    show_default=True,
    help="配置文件路径",
)
@click.option("--no-cache", is_flag=True, help="跳过缓存,强制重跑全部 pipeline")
@click.version_option(version="0.1.0", prog_name="bookvoice")
def main(
    input_path: Path | None,
    output_path: Path | None,
    skill: str,
    duration: int,
    config_path: Path,
    no_cache: bool,
) -> None:
    """BookVoice: 把书籍转成中文深度解读音频。"""
    console.print("[bold cyan]BookVoice[/bold cyan] [dim]v0.1.0[/dim]")
    console.print(f"  input    = {input_path}")
    console.print(f"  output   = {output_path}")
    console.print(f"  skill    = {skill}")
    console.print(f"  duration = {duration} min")
    console.print(f"  config   = {config_path}")
    console.print(f"  no_cache = {no_cache}")
    console.print()
    console.print(
        "[yellow]⚠ 五层 Pipeline 尚未接入 (P1-3 ~ P1-8)。当前仅为脚手架。[/yellow]"
    )


if __name__ == "__main__":
    main()
