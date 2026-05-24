"""CosyVoice 2 / SiliconFlow 真实链路集成测试。

默认 skip(pyproject.toml 的 pytest addopts 含 `-m 'not live'`)。
显式跑:`pytest -m live`。
缺 SILICONFLOW_API_KEY 时 skip 并显示原因(便于 CI 友好提示)。

cli.py 在 main() 里已经 `load_dotenv()`,但 pytest 不走 CLI 入口,
所以本文件单独尝试加载 .env(若 python-dotenv 可用,P1 已装)。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

# 尝试加载项目根的 .env,让本地开发者只需在 .env 写 key 即可
try:
    from dotenv import load_dotenv

    _project_root = Path(__file__).resolve().parents[2]
    load_dotenv(_project_root / ".env")
except ImportError:
    pass


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not os.getenv("SILICONFLOW_API_KEY"),
        reason="SILICONFLOW_API_KEY 未设置 — 跳过 cosyvoice live 测试",
    ),
]


def test_cosyvoice_real_short_chinese(tmp_path: Path) -> None:
    """合成 ~50 字中文 → MP3 落盘 + pydub 可加载 + duration > 1s。"""
    from core.schemas import Script, ScriptSection
    from core.tts_engine import synthesize

    script = Script(
        skill_used="analyst",
        duration_target_min=1,
        sections=[
            ScriptSection(
                id=1,
                title="测试段",
                text=(
                    "你好,这是一段用于验证 CosyVoice 2 真实合成的中文测试文本,"
                    "总共大约五十个字,旨在确认合成链路可端到端跑通。"
                ),
                emotion="neutral",
                pause_before_ms=0,
                pause_after_ms=200,
            )
        ],
    )

    output = tmp_path / "cosyvoice_smoke.mp3"
    result = synthesize(
        script,
        output,
        provider="cosyvoice",
        voice=None,
        timeout_sec=120.0,
    )

    assert result == output
    assert output.exists()
    assert output.stat().st_size > 1024  # 至少 1KB

    from pydub import AudioSegment

    audio = AudioSegment.from_mp3(str(output))
    assert audio.duration_seconds > 1.0  # 至少 1 秒音频
