# 0002 - PDF 解析采用 MinerU,不用 PyMuPDF

- **Status**: Accepted
- **Date**: 2026-05-23
- **Deciders**: 用户 + Claude

## Context and Problem Statement

BookVoice 主要做中文书,PDF 解析是 Pipeline 第一层。原始需求文档(Kiro)推荐 PyMuPDF,但调研发现两个关键问题:License 与中文支持。

## Decision Drivers

- ✅ 中文 PDF(复杂版式、扫描件、可能含公式)
- ✅ License 干净(用户后续可能商业化)
- ✅ 不依赖 GPU(用户机器)
- ✅ 不联网时也能跑(模型本地化 OK,API 调用不行)

## Considered Options

1. **PyMuPDF** — 经典 Python PDF 库,快,**AGPL-3.0**
2. **pdfplumber** — 高精度表格,MIT,但中文版式弱
3. **MinerU** — 上海 AI Lab,Apache-2.0,**2025 中文 PDF 解析事实标准**
4. **PaddleOCR + 自实现** — 完全可控但工作量大

## Decision Outcome

**Chosen option**: **MinerU,全部上**(用户明确确认)

### 理由

- **License**: Apache-2.0,商业化无忧(PyMuPDF 的 AGPL 是商业化禁区)
- **中文优势**: MinerU 专门优化 CJK 复杂版式 + 扫描件 + 公式,是 2025 年中文 PDF 解析事实标准
- **部署**: 支持 pipeline 模式(CPU 可跑),不强求 GPU
- **用户决策**: 用户明确说"MinerU 全部上"(不要先用轻量 pypdf 再升级)

### 正面后果

- ✅ 中文 PDF 质量保证
- ✅ License 完全干净
- ✅ 扫描件 / 含图书籍也能处理(其他工具不行)

### 负面后果 / 取舍

- ❌ **首次运行下载 ~1-2GB 模型** — 在 docs 和首次运行 UI 中提示
- ❌ 比 PyMuPDF 慢 2-5 倍 — 对 BookVoice 整体处理时间(5 分钟级)可接受
- ❌ 依赖 PyTorch — 安装 size 较大;接受

## Pros and Cons of the Options

### PyMuPDF
- ✅ 快、稳、社区大
- ❌ **AGPL-3.0**,商业化禁忌
- ❌ 中文复杂版式不如 MinerU

### pdfplumber
- ✅ MIT,license OK
- ❌ 中文版式弱,扫描件不支持

### MinerU
- ✅ Apache-2.0,中文 SOTA,扫描件支持
- ⚠️ 首次下载模型大,处理速度慢

### PaddleOCR + 自实现
- ❌ 工作量太大,不在 MVP 范围

## Links

- MinerU: https://github.com/opendatalab/MinerU
- PyMuPDF License 问题讨论: https://github.com/pymupdf/PyMuPDF/discussions
- 2025 中文 PDF 解析对比: 本对话历史 P0-1 调研报告
