"""Parser 单元测试。

覆盖:
    - TXT: 编码 fallback / 多章节启发式切分 / 无章节兜底
    - DOCX: Heading 1/2 切分 / 元数据
    - MD: H1/H2 切分 / 标题提取
    - PDF: mock mineru CLI (不依赖真实 mineru 安装)
    - 错误路径: 不存在 / 目录 / 不支持后缀
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from core.parser import (
    MinerUNotInstalledError,
    ParserError,
    UnsupportedFormatError,
    parse,
)


# ---------------------------------------------------------------------------
# 错误路径
# ---------------------------------------------------------------------------

def test_parse_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        parse(tmp_path / "nope.txt")


def test_parse_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(ParserError, match="目录"):
        parse(tmp_path)


def test_parse_unsupported_format_raises(tmp_path: Path) -> None:
    weird = tmp_path / "book.xyz"
    weird.write_text("hi", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError, match="不支持"):
        parse(weird)


# ---------------------------------------------------------------------------
# TXT
# ---------------------------------------------------------------------------

def test_parse_txt_utf8_with_chapters(tmp_path: Path) -> None:
    txt = tmp_path / "novel.txt"
    txt.write_text(
        "第一章 开端\n这是第一章的内容。\n\n第二章 转折\n这是第二章的内容。\n",
        encoding="utf-8",
    )
    book = parse(txt)
    assert book.metadata.title == "novel"
    assert book.metadata.source_format == "txt"
    assert len(book.chapters) == 2
    assert book.chapters[0].title.startswith("第一章")
    assert "第一章的内容" in book.chapters[0].content
    assert book.chapters[1].title.startswith("第二章")
    assert book.metadata.word_count > 0


def test_parse_txt_no_chapters_single_chapter_fallback(tmp_path: Path) -> None:
    txt = tmp_path / "essay.txt"
    txt.write_text("一段没有任何章节标题的文字,只是一段独立的散文。", encoding="utf-8")
    book = parse(txt)
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "essay"


def test_parse_txt_gbk_encoding_fallback(tmp_path: Path) -> None:
    txt = tmp_path / "gbk.txt"
    txt.write_bytes(
        "第一章 你好\n中文内容。\n第二章 再见\n再见啦。\n".encode("gbk")
    )
    book = parse(txt)
    assert "你好" in book.chapters[0].title
    assert "中文内容" in book.chapters[0].content


def test_parse_txt_chapter_chinese_numerals(tmp_path: Path) -> None:
    txt = tmp_path / "cn.txt"
    txt.write_text(
        "第一回 引子\n内容一。\n第二回 起兴\n内容二。\n",
        encoding="utf-8",
    )
    book = parse(txt)
    assert len(book.chapters) == 2
    assert "第一回" in book.chapters[0].title


def test_parse_txt_english_chapter_marker(tmp_path: Path) -> None:
    txt = tmp_path / "en.txt"
    txt.write_text(
        "Chapter 1 Intro\nFirst chapter body.\nChapter 2 Body\nSecond.\n",
        encoding="utf-8",
    )
    book = parse(txt)
    assert len(book.chapters) == 2


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def test_parse_md_h1_h2(tmp_path: Path) -> None:
    md = tmp_path / "book.md"
    md.write_text(
        "# 一本好书\n\n## 第一章\n第一章内容。\n\n## 第二章\n第二章内容。\n",
        encoding="utf-8",
    )
    book = parse(md)
    assert book.metadata.source_format == "md"
    assert book.metadata.title == "一本好书"
    # 三个 heading: H1 + 2 个 H2 → 3 个 chapter
    assert len(book.chapters) == 3
    assert book.chapters[1].title == "第一章"


def test_parse_md_no_heading(tmp_path: Path) -> None:
    md = tmp_path / "flat.md"
    md.write_text("仅有正文,无任何 heading。", encoding="utf-8")
    book = parse(md)
    assert len(book.chapters) == 1
    assert book.chapters[0].title == "全文"


def test_parse_markdown_extension(tmp_path: Path) -> None:
    md = tmp_path / "book.markdown"
    md.write_text("# t\n\n内容。", encoding="utf-8")
    book = parse(md)
    assert book.metadata.source_format == "md"


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

def _make_docx(path: Path, chapters: list[tuple[str, str]], title: str = "", author: str = "") -> None:
    import docx

    doc = docx.Document()
    if title:
        doc.core_properties.title = title
    if author:
        doc.core_properties.author = author
    for chapter_title, content in chapters:
        doc.add_heading(chapter_title, level=1)
        for para in content.split("\n"):
            if para.strip():
                doc.add_paragraph(para)
    doc.save(str(path))


def test_parse_docx_with_headings(tmp_path: Path) -> None:
    docx_path = tmp_path / "book.docx"
    _make_docx(
        docx_path,
        chapters=[
            ("第一章 引子", "这是第一章的正文。\n第二段。"),
            ("第二章 发展", "第二章正文。"),
        ],
        title="测试书",
        author="某作者",
    )
    book = parse(docx_path)
    assert book.metadata.source_format == "docx"
    assert book.metadata.title == "测试书"
    assert book.metadata.author == "某作者"
    assert len(book.chapters) == 2
    assert book.chapters[0].title == "第一章 引子"
    assert "第一章的正文" in book.chapters[0].content


def test_parse_docx_no_heading_uses_stem(tmp_path: Path) -> None:
    """没设置 title 也没 Heading 时,应回退到文件名 stem。"""
    docx_path = tmp_path / "plain.docx"
    import docx as docx_mod

    doc = docx_mod.Document()
    doc.add_paragraph("纯段落,没标题")
    doc.save(str(docx_path))
    book = parse(docx_path)
    assert book.metadata.title == "plain"
    assert len(book.chapters) == 1


# ---------------------------------------------------------------------------
# PDF (mock mineru CLI)
# ---------------------------------------------------------------------------

def _fake_mineru_run_factory(md_content: str):
    """构造一个 fake subprocess.run,它会把 md_content 写到 output_dir。"""

    def fake_run(cmd, **kwargs):
        # cmd = [mineru, "-p", input, "-o", output_dir, "-b", "pipeline"]
        output_dir = Path(cmd[4])
        subdir = output_dir / "fake_book" / "auto"
        subdir.mkdir(parents=True, exist_ok=True)
        (subdir / "fake_book.md").write_text(md_content, encoding="utf-8")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="ok", stderr="")

    return fake_run


def test_parse_pdf_via_mineru_mock(tmp_path: Path) -> None:
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")  # 文件内容不重要,mineru 被 mock

    md = "# 测试 PDF\n\n## 章节一\n章节一正文。\n\n## 章节二\n章节二正文。"
    with patch("core.parser.shutil.which", return_value="/fake/mineru"), \
         patch("core.parser.subprocess.run", side_effect=_fake_mineru_run_factory(md)):
        book = parse(pdf)

    assert book.metadata.source_format == "pdf"
    assert book.metadata.title == "测试 PDF"
    assert len(book.chapters) == 3  # H1 + 2 H2
    assert "章节一正文" in book.chapters[1].content


def test_parse_pdf_missing_mineru_raises(tmp_path: Path) -> None:
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with patch("core.parser.shutil.which", return_value=None):
        with pytest.raises(MinerUNotInstalledError, match='mineru\\[pipeline\\]'):
            parse(pdf)


def test_parse_pdf_mineru_failure_raises(tmp_path: Path) -> None:
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fail_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd, returncode=2, stdout="", stderr="some mineru error"
        )

    with patch("core.parser.shutil.which", return_value="/fake/mineru"), \
         patch("core.parser.subprocess.run", side_effect=fail_run):
        with pytest.raises(ParserError, match="mineru 解析失败"):
            parse(pdf)


def test_parse_pdf_mineru_no_output_md_raises(tmp_path: Path) -> None:
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def empty_run(cmd, **kwargs):
        # 不写任何文件
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    with patch("core.parser.shutil.which", return_value="/fake/mineru"), \
         patch("core.parser.subprocess.run", side_effect=empty_run):
        with pytest.raises(ParserError, match="找不到 markdown"):
            parse(pdf)


# ---------------------------------------------------------------------------
# 字数统计
# ---------------------------------------------------------------------------

def test_word_count_chinese_plus_english(tmp_path: Path) -> None:
    txt = tmp_path / "mix.txt"
    txt.write_text("你好 hello world 中文混合", encoding="utf-8")
    book = parse(txt)
    # 中文字符: 6 (你好中文混合)  + 英文单词: 2 (hello, world) = 8
    assert book.metadata.word_count == 8
