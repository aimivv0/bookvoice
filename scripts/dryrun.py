"""End-to-end dryrun(不跑 TTS),验证 LLM 链路 + prompt 质量。

构造一本 ~500 字 mini 假书 → Analyzer → Style Router → Script Generator,
打印 LLM 真实返回与最终 Script。预计耗时 30-60 秒,几分钱 token 成本。

用法:
    python scripts/dryrun.py [--duration 3] [--skill auto|analyst|...]
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

# 让 import core.* 找到项目根
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from core.analyzer import analyze  # noqa: E402
from core.llm import LLM  # noqa: E402
from core.schemas import BookMetadata, Chapter, ParsedBook, SkillName  # noqa: E402
from core.script_gen import generate as script_generate  # noqa: E402
from core.style_router import route  # noqa: E402
from core.tts_engine import DEFAULT_VOICE, synthesize as tts_synthesize  # noqa: E402


SAMPLE_BOOK = ParsedBook(
    metadata=BookMetadata(
        title="深度工作的小练习",
        author="测试作者",
        word_count=500,
        source_format="txt",
    ),
    chapters=[
        Chapter(
            index=1,
            title="为什么深度工作越来越稀缺",
            content=(
                "在过去十年,知识工作者的注意力被切碎到难以置信的程度。"
                "平均每三分钟就有一次中断 — 消息、邮件、推送、社交。"
                "但产生真正价值的工作,需要的不是更长的时间,而是更深的专注。"
                "作者把这种无中断、高强度、产出高价值的工作状态称为深度工作。\n\n"
                "深度工作的核心特征有三点。"
                "第一,认知极限附近运转,处理别人觉得难的问题。"
                "第二,不可替代,这种状态产出的东西不能被自动化也不能被外包。"
                "第三,稀缺,因为大部分人已经丧失了这种能力。\n\n"
                "最讽刺的是,在工具越来越多的时代,我们反而越来越不会专注。"
                "社交媒体公司,核心商业模式就是争夺你的注意力。"
                "你在它们身上花的每一分钟,都是你在深度工作上没花的一分钟。\n\n"
                "作者给出一个具体的练习:每天选定一段不少于 60 分钟的"
                "无打扰窗口,把手机放到另一个房间,把社交媒体网页关掉,"
                "专注做一件最重要的事。"
                "坚持四周,你会重新找回你以为已经丧失的专注力。"
            ),
            word_count=500,
        )
    ],
    raw_text="",
)


def hr(label: str, char: str = "=") -> None:
    print(f"\n{char * 70}")
    print(label)
    print(char * 70)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--duration", type=int, default=3, help="目标音频时长(分钟),默认 3"
    )
    parser.add_argument(
        "--skill",
        default="auto",
        help="auto(用 router 选)或显式 skill 名:storyteller/analyst/teacher/philosopher/narrator",
    )
    parser.add_argument(
        "--tts",
        action="store_true",
        help="跑完 ScriptGen 后顺手合成 MP3 到 output/dryrun.mp3(需要 ffmpeg)",
    )
    parser.add_argument(
        "--voice",
        default=DEFAULT_VOICE,
        help=f"Edge-TTS 声音名(默认 {DEFAULT_VOICE})",
    )
    args = parser.parse_args()

    provider = os.getenv("BOOKVOICE_LLM_PROVIDER", "deepseek")
    model_env = os.getenv("BOOKVOICE_LLM_MODEL", "(provider 默认)")
    print(f"[provider] {provider}")
    print(f"[model]    {model_env}")
    print(f"[duration] {args.duration} 分钟")

    t0 = time.time()
    llm = LLM(provider=provider)

    # --------- Step 1: Analyzer ---------
    hr("Step 1/3  Analyzer  (类型识别 + 论点提炼)")
    t_step = time.time()
    analysis = analyze(SAMPLE_BOOK, llm=llm)
    print(f"[took] {time.time() - t_step:.1f}s")
    print(f"\nbook_type   : {analysis.book_type}  (confidence={analysis.confidence})")
    print(f"summary     : {analysis.summary}")
    print(f"\ncore_themes :")
    for s in analysis.core_themes:
        print(f"  - {s}")
    print(f"\nkey_insights:")
    for s in analysis.key_insights:
        print(f"  - {s}")
    print(f"\nquotes:")
    for q in analysis.quotes:
        print(f"  - {q}")
    print(f"\nkey_chapters: {analysis.key_chapters}")

    # --------- Step 2: Router ---------
    hr("Step 2/3  Style Router  (选 SKILL)")
    if args.skill == "auto":
        skill: SkillName = route(analysis)
        print(f"router 输出:book_type={analysis.book_type} -> skill = {skill}")
    else:
        skill = args.skill  # type: ignore[assignment]
        print(f"用户指定:skill = {skill}")

    # --------- Step 3: Script Generator ---------
    hr(f"Step 3/3  Script Generator  (skill={skill}, {args.duration} 分钟)")
    t_step = time.time()
    script = script_generate(
        analysis, SAMPLE_BOOK.metadata, skill, args.duration, llm=llm
    )
    print(f"[took] {time.time() - t_step:.1f}s")
    print(
        f"\nsections   : {len(script.sections)} 段"
        f"\ntotal_words: {script.total_words} 字 (目标 ~{args.duration * 280} 字)"
        f"\nduration   : {script.estimated_duration_sec:.0f}s "
        f"({script.estimated_duration_sec / 60:.1f} 分钟,目标 {args.duration} 分钟)"
    )

    for s in script.sections:
        hr(
            f"[{s.id}] {s.title}  "
            f"({s.emotion}, {s.duration_estimate_sec:.0f}s, "
            f"pause_before={s.pause_before_ms}ms, pause_after={s.pause_after_ms}ms)",
            char="-",
        )
        print(s.text)

    # --------- Step 4 (可选): TTS ---------
    if args.tts:
        hr(f"Step 4/4  TTS  (voice={args.voice})")
        out_path = ROOT / "output" / "dryrun.mp3"
        t_step = time.time()
        tts_synthesize(script, out_path, voice=args.voice)
        size_kb = out_path.stat().st_size / 1024
        print(f"[took] {time.time() - t_step:.1f}s")
        print(f"[file] {out_path}")
        print(f"[size] {size_kb:.0f} KB")

    hr("[OK] 跑通了")
    print(f"总耗时: {time.time() - t0:.1f}s")
    if args.tts:
        print(f"\n听一下:用任意播放器打开 {ROOT / 'output' / 'dryrun.mp3'}")
    else:
        print(
            "如果上面 Analyzer 抓得准 + Script 听起来"
            "口语化、有信息密度、有可落地的建议,说明链路 OK。\n"
            "下一步:决定是 P1-7 TTS,还是先迭代 prompt。"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
