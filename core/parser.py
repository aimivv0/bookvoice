"""Layer 1: Parser — 文件解析。

支持格式 (P1-3):
    - .pdf          → MinerU CLI (pipeline 模式) 转 markdown 后切章
    - .txt          → 内置 codec + 中文章节标题启发式切分
    - .docx         → python-docx + Heading 1/2 切分
    - .md/.markdown → 内置 markdown 解析 + H1/H2 切分

输出:standardized ParsedBook (见 core/schemas.py)

PDF 解析依赖外部命令 `mineru`:
    pip install "mineru[pipeline]"

国内首次运行建议:
    set MINERU_MODEL_SOURCE=modelscope  (Windows)
    export MINERU_MODEL_SOURCE=modelscope  (macOS/Linux)
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable

from core.schemas import BookMetadata, Chapter, ParsedBook

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = (".pdf", ".txt", ".docx", ".md", ".markdown")

DEFAULT_TEXT_ENCODINGS: tuple[str, ...] = ("utf-8", "utf-8-sig", "gbk", "gb18030", "utf-16")


class ParserError(Exception):
    """解析相关错误的基类。"""


class UnsupportedFormatError(ParserError):
    """文件后缀不在支持范围内。"""


class MinerUNotInstalledError(ParserError):
    """mineru CLI 未安装或不在 PATH 中。"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse(path: Path | str) -> ParsedBook:
    """解析任意支持的书籍文件,返回标准化 ParsedBook。

    Raises:
        FileNotFoundError: 文件不存在
        UnsupportedFormatError: 不支持的后缀
        MinerUNotInstalledError: PDF 输入且 mineru CLI 不在 PATH
        ParserError: 其他解析失败
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    if path.is_dir():
        raise ParserError(f"输入是目录而非文件: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix == ".txt":
        return _parse_txt(path)
    if suffix == ".docx":
        return _parse_docx(path)
    if suffix in (".md", ".markdown"):
        return _parse_md(path)
    raise UnsupportedFormatError(
        f"不支持的格式 {suffix!r}。支持: {', '.join(SUPPORTED_FORMATS)}"
    )


# ---------------------------------------------------------------------------
# TXT
# ---------------------------------------------------------------------------

def _parse_txt(path: Path) -> ParsedBook:
    text = _read_text_with_fallback(path)
    chapters = _split_txt_into_chapters(text) or [
        Chapter(index=1, title=path.stem, content=text, word_count=_count_words(text))
    ]
    return ParsedBook(
        metadata=BookMetadata(
            title=path.stem,
            author="",
            word_count=sum(ch.word_count for ch in chapters),
            source_format="txt",
        ),
        chapters=chapters,
        raw_text=text,
    )


_TXT_CHAPTER_HEADER_RE = re.compile(
    r"^\s*(?:"
    r"第\s*[一二三四五六七八九十百千万零0-9]+\s*[章回节卷部篇].*"
    r"|Chapter\s+\d+.*"
    r")\s*$",
    re.MULTILINE | re.IGNORECASE,
)


def _split_txt_into_chapters(text: str) -> list[Chapter]:
    """TXT 启发式章节切分:'第X章' / 'Chapter X' / '第X回' 等。"""
    matches = list(_TXT_CHAPTER_HEADER_RE.finditer(text))
    if len(matches) < 2:
        return []

    chapters: list[Chapter] = []
    for i, m in enumerate(matches):
        title_line = m.group(0).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        chapters.append(
            Chapter(
                index=i + 1,
                title=title_line[:80],
                content=content,
                word_count=_count_words(content),
            )
        )
    return chapters


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

def _parse_docx(path: Path) -> ParsedBook:
    import docx  # python-docx

    doc = docx.Document(str(path))
    cp = doc.core_properties
    title = (cp.title or "").strip() or path.stem
    author = (cp.author or "").strip()

    chapters: list[Chapter] = []
    current_title: str | None = None
    current_buf: list[str] = []

    def flush() -> None:
        if not current_buf and current_title is None:
            return
        content = "\n".join(current_buf).strip()
        chapters.append(
            Chapter(
                index=len(chapters) + 1,
                title=current_title or f"章节 {len(chapters) + 1}",
                content=content,
                word_count=_count_words(content),
            )
        )

    for para in doc.paragraphs:
        style = (para.style.name or "").lower() if para.style else ""
        text = para.text.strip()
        if "heading 1" in style or "heading 2" in style:
            flush()
            current_title = text
            current_buf = []
        else:
            if text:
                current_buf.append(text)

    flush()

    if not chapters:
        raw = "\n".join(p.text for p in doc.paragraphs).strip()
        chapters = [Chapter(index=1, title=title, content=raw, word_count=_count_words(raw))]

    raw_text = "\n\n".join(ch.content for ch in chapters)
    return ParsedBook(
        metadata=BookMetadata(
            title=title,
            author=author,
            word_count=sum(ch.word_count for ch in chapters),
            source_format="docx",
        ),
        chapters=chapters,
        raw_text=raw_text,
    )


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

_MD_HEADING_RE = re.compile(r"^(#{1,2})\s+(.+?)\s*$", re.MULTILINE)
_MD_TITLE_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


def _parse_md(path: Path) -> ParsedBook:
    text = _read_text_with_fallback(path)
    chapters = _split_md_into_chapters(text)
    title_match = _MD_TITLE_H1_RE.search(text)
    title = title_match.group(1).strip() if title_match else path.stem
    return ParsedBook(
        metadata=BookMetadata(
            title=title,
            author="",
            word_count=sum(ch.word_count for ch in chapters),
            source_format="md",
        ),
        chapters=chapters,
        raw_text=text,
    )


def _split_md_into_chapters(text: str) -> list[Chapter]:
    matches = list(_MD_HEADING_RE.finditer(text))
    if not matches:
        return [
            Chapter(index=1, title="全文", content=text.strip(), word_count=_count_words(text))
        ]

    chapters: list[Chapter] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        chapters.append(
            Chapter(
                index=i + 1,
                title=m.group(2).strip(),
                content=content,
                word_count=_count_words(content),
            )
        )
    return chapters


# ---------------------------------------------------------------------------
# PDF (via MinerU CLI)
# ---------------------------------------------------------------------------

def _parse_pdf(path: Path) -> ParsedBook:
    mineru_cmd = _locate_mineru_command()
    with tempfile.TemporaryDirectory(prefix="bookvoice_mineru_") as tmp:
        output_dir = Path(tmp)
        logger.info("MinerU 解析 %s → %s", path, output_dir)
        _run_mineru(mineru_cmd, path, output_dir)
        md_path = _pick_main_markdown(output_dir)
        text = md_path.read_text(encoding="utf-8")

    chapters = _split_md_into_chapters(text)
    title_match = _MD_TITLE_H1_RE.search(text)
    return ParsedBook(
        metadata=BookMetadata(
            title=(title_match.group(1).strip() if title_match else path.stem),
            author="",
            word_count=sum(ch.word_count for ch in chapters),
            source_format="pdf",
        ),
        chapters=chapters,
        raw_text=text,
    )


def _locate_mineru_command() -> str:
    cmd = shutil.which("mineru")
    if not cmd:
        raise MinerUNotInstalledError(
            "未找到 mineru 命令。请安装:\n"
            '  pip install "mineru[pipeline]"\n'
            "(首次运行时会下载 ~1-2GB 模型文件;"
            "国内推荐设置环境变量 MINERU_MODEL_SOURCE=modelscope)"
        )
    return cmd


def _run_mineru(mineru_cmd: str, input_path: Path, output_dir: Path) -> None:
    result = subprocess.run(
        [mineru_cmd, "-p", str(input_path), "-o", str(output_dir), "-b", "pipeline"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise ParserError(
            f"mineru 解析失败 (exit={result.returncode}):\n"
            f"stdout: {result.stdout[-500:]}\n"
            f"stderr: {result.stderr[-500:]}"
        )


def _pick_main_markdown(output_dir: Path) -> Path:
    md_files = list(output_dir.rglob("*.md"))
    if not md_files:
        raise ParserError(f"mineru 输出目录里找不到 markdown 文件: {output_dir}")
    return max(md_files, key=lambda p: p.stat().st_size)


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

_CHINESE_CHAR_RE = re.compile(r"[一-鿿]")
_ENGLISH_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")


def _count_words(text: str) -> int:
    """中文字符数 + 英文单词数(近似字数)。"""
    return len(_CHINESE_CHAR_RE.findall(text)) + len(_ENGLISH_WORD_RE.findall(text))


def _read_text_with_fallback(
    path: Path, encodings: Iterable[str] = DEFAULT_TEXT_ENCODINGS
) -> str:
    last_err: UnicodeDecodeError | None = None
    for enc in encodings:
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError as e:
            last_err = e
            continue
    raise ParserError(
        f"无法解码 {path};尝试过编码: {list(encodings)};最后一次错误: {last_err}"
    )
