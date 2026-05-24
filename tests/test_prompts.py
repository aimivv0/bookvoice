"""prompts/ 模板验证。

确保:
1. 6 个 prompt 文件存在且非空
2. 模板占位符语法正确 (用样本变量 .format_map() 不抛错)
3. JSON 例子里的 {} 都正确转义为 {{}}(否则 format 会把它当占位符)
"""
from __future__ import annotations

from pathlib import Path

import pytest

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

SKILL_PROMPTS = (
    "storyteller.txt",
    "analyst.txt",
    "teacher.txt",
    "philosopher.txt",
    "narrator.txt",
)
ANALYZER_PROMPT = "analyzer.txt"

# 提供给 SKILL prompt 的所有变量(P1-6 实际渲染时也用这套)
SKILL_VARIABLES = {
    "book_title": "失控",
    "book_author": "凯文·凯利",
    "book_type": "business",
    "summary": "一句话总结",
    "core_themes": "- 主题1\n- 主题2",
    "key_insights": "- 洞察1\n- 洞察2",
    "quotes": "「金句1」\n「金句2」",
    "duration_min": 30,
    "target_words": 8400,
}

# Analyzer prompt 额外需要 book_content
ANALYZER_VARIABLES = {
    **SKILL_VARIABLES,
    "book_content": "(模拟书籍内容文本)",
}


@pytest.fixture
def prompts_dir() -> Path:
    return PROMPTS_DIR


@pytest.mark.parametrize("filename", [*SKILL_PROMPTS, ANALYZER_PROMPT])
def test_prompt_file_exists_non_empty(prompts_dir: Path, filename: str) -> None:
    path = prompts_dir / filename
    assert path.exists(), f"prompt 不存在: {filename}"
    content = path.read_text(encoding="utf-8")
    assert len(content) > 200, f"prompt 太短(<200 字),疑似空文件: {filename}"


@pytest.mark.parametrize("filename", SKILL_PROMPTS)
def test_skill_prompt_renders_with_sample_variables(prompts_dir: Path, filename: str) -> None:
    """用样本变量 .format_map 渲染,验证占位符语法。

    若 JSON 例子里的 `{` `}` 未转义为 `{{` `}}`,format_map 会抛 KeyError 或 ValueError。
    """
    template = (prompts_dir / filename).read_text(encoding="utf-8")
    try:
        rendered = template.format_map(SKILL_VARIABLES)
    except (KeyError, ValueError, IndexError) as e:
        pytest.fail(f"{filename} 渲染失败: {type(e).__name__}: {e}")

    # 渲染后所有变量应该消失
    for var in SKILL_VARIABLES:
        assert "{" + var + "}" not in rendered, f"{filename} 渲染后仍含占位符 {{{var}}}"


def test_analyzer_prompt_renders_with_sample_variables(prompts_dir: Path) -> None:
    template = (prompts_dir / ANALYZER_PROMPT).read_text(encoding="utf-8")
    try:
        rendered = template.format_map(ANALYZER_VARIABLES)
    except (KeyError, ValueError, IndexError) as e:
        pytest.fail(f"{ANALYZER_PROMPT} 渲染失败: {type(e).__name__}: {e}")
    assert "{book_content}" not in rendered


@pytest.mark.parametrize("filename", SKILL_PROMPTS)
def test_skill_prompt_contains_required_placeholders(prompts_dir: Path, filename: str) -> None:
    """SKILL prompt 必须包含约定的关键占位符。"""
    content = (prompts_dir / filename).read_text(encoding="utf-8")
    required = ["{book_title}", "{book_type}", "{summary}", "{duration_min}", "{target_words}"]
    missing = [p for p in required if p not in content]
    assert not missing, f"{filename} 缺占位符: {missing}"


def test_analyzer_prompt_contains_book_content_placeholder(prompts_dir: Path) -> None:
    """Analyzer 接收的是原文,必须有 book_content 占位符。"""
    content = (prompts_dir / ANALYZER_PROMPT).read_text(encoding="utf-8")
    assert "{book_content}" in content


@pytest.mark.parametrize("filename", SKILL_PROMPTS)
def test_skill_prompt_mentions_json_output(prompts_dir: Path, filename: str) -> None:
    """SKILL prompt 必须明确要求 JSON 输出 + sections 字段。"""
    content = (prompts_dir / filename).read_text(encoding="utf-8")
    assert "JSON" in content, f"{filename} 没提到 JSON"
    assert '"sections"' in content, f'{filename} 没提到 "sections" 字段'


@pytest.mark.parametrize("filename", SKILL_PROMPTS)
def test_skill_prompt_lists_emotion_enum(prompts_dir: Path, filename: str) -> None:
    """SKILL prompt 必须列出与 schemas.Emotion 一致的枚举值。"""
    content = (prompts_dir / filename).read_text(encoding="utf-8")
    for emotion in ("neutral", "warm", "serious", "excited", "reflective"):
        assert emotion in content, f"{filename} 缺 emotion 值 {emotion!r}"
