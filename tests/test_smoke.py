"""冒烟测试: 确保 P1-1 脚手架可以 import,目录结构完整。

这是 P1-1 唯一应该通过的测试。P1-3 之后的真实功能测试在其他 test_*.py。
"""
from __future__ import annotations

from pathlib import Path

import pytest


def test_core_package_importable() -> None:
    import core
    import core.analyzer
    import core.llm
    import core.parser
    import core.schemas
    import core.script_gen
    import core.style_router
    import core.tts_engine
    assert core.__doc__


def test_skills_package_importable() -> None:
    import skills
    from skills import analyst, narrator, philosopher, storyteller, teacher
    assert all(m.SKILL_NAME for m in (storyteller, analyst, teacher, philosopher, narrator))


def test_cli_importable() -> None:
    import cli
    assert callable(cli.main)


def test_schemas_dataclasses() -> None:
    from core.schemas import (
        BookAnalysis,
        BookMetadata,
        Chapter,
        ParsedBook,
        Script,
        ScriptSection,
    )
    book = ParsedBook(
        metadata=BookMetadata(title="t", author="a"),
        chapters=[Chapter(index=1, title="c", content="...", word_count=0)],
    )
    assert book.metadata.title == "t"

    analysis = BookAnalysis(book_type="business", confidence=0.9)
    assert analysis.book_type == "business"

    script = Script(skill_used="analyst", duration_target_min=30)
    script.sections.append(ScriptSection(id=1, title="x", text="y"))
    assert script.sections[0].emotion == "neutral"


@pytest.mark.parametrize(
    "module_path,callable_name",
    [
        # P1-3 已实现 core.parser.parse
        # P1-5 已实现 core.analyzer.analyze
        # P1-6 已实现 core.style_router.route 与 core.script_gen.generate
        # 剩 core.tts_engine.synthesize 待 P1-7
        ("core.tts_engine", "synthesize"),
    ],
)
def test_layer_entrypoints_raise_not_implemented(module_path: str, callable_name: str) -> None:
    """尚未实现的 Layer 入口函数应该抛 NotImplementedError。"""
    import importlib
    mod = importlib.import_module(module_path)
    fn = getattr(mod, callable_name)
    with pytest.raises(NotImplementedError):
        # 用最少必要参数触发;不同函数签名差异较大,直接用空 args 也会触发
        try:
            fn(None)  # type: ignore[arg-type]
        except TypeError:
            # 签名要求更多参数时,补到调用为止
            try:
                fn(None, None)  # type: ignore[arg-type]
            except TypeError:
                fn(None, None, 30)  # type: ignore[arg-type]


def test_project_layout(tmp_path: Path) -> None:
    """关键文件存在。"""
    root = Path(__file__).resolve().parent.parent
    for rel in (
        "cli.py",
        "config.yaml",
        ".env.example",
        "pyproject.toml",
        "requirements.txt",
        "requirements-dev.txt",
        "core/__init__.py",
        "skills/__init__.py",
        "prompts",
    ):
        assert (root / rel).exists(), f"missing: {rel}"
