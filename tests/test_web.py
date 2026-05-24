"""tests/test_web.py — Gradio Web Dashboard handler 测试。

不启动 server,只验 `build_ui()` 结构 + `generate(...)` handler 行为。
所有 pipeline.run 调用全 mock。
"""
from __future__ import annotations

import gradio as gr

import web


# ---------------------------------------------------------------------------
# T5: 骨架 smoke
# ---------------------------------------------------------------------------

def test_build_ui_returns_blocks():
    """build_ui() 应返回 gr.Blocks 实例,不真正 launch。"""
    demo = web.build_ui()
    assert isinstance(demo, gr.Blocks)


def test_supported_ext_covers_five_formats():
    assert set(web.SUPPORTED_EXT) == {".pdf", ".txt", ".md", ".markdown", ".docx"}


def test_skill_options_has_auto_plus_five_skills():
    expected = {"auto", "storyteller", "analyst", "teacher", "philosopher", "narrator"}
    assert set(web.SKILL_OPTIONS) == expected
    assert len(web.SKILL_OPTIONS) == 6
