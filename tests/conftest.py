"""pytest 全局配置 / fixtures。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture(autouse=True, scope="session")
def _clean_test_history_artifacts():
    """Remove dummy 't' entries left by previous test runs in the real history file."""
    history_file = PROJECT_ROOT / "output" / ".history.json"
    if history_file.exists():
        try:
            entries = json.loads(history_file.read_text(encoding="utf-8"))
            cleaned = [e for e in entries if e.get("book_title") != "t"]
            if len(cleaned) != len(entries):
                history_file.write_text(
                    json.dumps(cleaned, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
        except Exception:
            pass
    yield
