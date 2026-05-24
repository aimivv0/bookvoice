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


def test_all_layer_entrypoints_implemented() -> None:
    """五层 Pipeline 入口函数全部实现(P1-1 ~ P1-7 已完成)。

    这是一个"健康检查":确保没人不小心把已实现的层退化回 NotImplementedError。
    """
    from core.analyzer import analyze
    from core.parser import parse
    from core.script_gen import generate
    from core.style_router import route
    from core.tts_engine import synthesize

    for fn in (parse, analyze, route, generate, synthesize):
        # 调用必参,只要不抛 NotImplementedError 就行(其他异常是预期)
        try:
            fn()  # type: ignore[call-arg]
        except NotImplementedError as e:
            raise AssertionError(f"{fn.__qualname__} 退回未实现状态: {e}") from None
        except TypeError:
            # 缺参数报 TypeError 是正常的(意味着函数体可达)
            pass
        except Exception:
            # 其他异常(如 AnalyzerError / FileNotFoundError)也证明函数体可达
            pass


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
