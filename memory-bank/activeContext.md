# activeContext — 当前焦点

> **这是最重要的文件。** 切换对话 / 重启会话后,agent 必须读完本文件才知道"上次停在哪、现在该做什么"。

**最后更新**: 2026-05-24
**当前阶段**: P1-3 完成,可选 P1-7 或 P1-5 推进

---

## 现在在做什么

✅ **P1-3 Parser 完成**(Layer 1)。

- ✅ `core/parser.py`(~260 行):
  - 公开入口 `parse(path) → ParsedBook`,按后缀分派
  - **TXT**:编码 fallback(utf-8 / utf-8-sig / gbk / gb18030 / utf-16)+ 启发式章节切分(`第X章` `第X回` `Chapter X`)
  - **DOCX**:python-docx,按 `Heading 1/2` 切章,读 core_properties (title/author)
  - **MD/.markdown**:H1/H2 切章,H1 当书名
  - **PDF**:subprocess 调 `mineru` CLI (`-b pipeline`),输出 markdown 后复用 MD 切章
  - 异常体系:`ParserError` / `UnsupportedFormatError` / `MinerUNotInstalledError`
  - 字数统计:中文字符 + 英文单词近似
- ✅ `tests/test_parser.py`(18 个测试):
  - 错误路径 3 个(不存在 / 目录 / 不支持后缀)
  - TXT 5 个(utf8/gbk fallback/中文章节/英文章节/无章节兜底)
  - MD 3 个(H1+H2/无 heading/.markdown 后缀)
  - DOCX 2 个(带 Heading/无 Heading 回落 stem)
  - PDF 4 个(**mock mineru CLI**:成功 / 缺命令 / 非 0 退出 / 无 md 输出)
  - 字数统计 1 个
- ✅ Smoke test 调整:从"占位入口测试"中移除 `core.parser.parse`(已实现)

**验证**:`pytest` 全套 **71/71 通过**(smoke 9 + LLM 16 + prompts 28 + parser 18)。
**未验证**:**真实 PDF 经 mineru CLI 解析未跑过**(mineru 包未装,首次运行还要下 1-2GB 模型)。但 mock 路径覆盖了完整调用链,真实跑只需要装 mineru + 1 个真实 PDF fixture。

## 下一步(立即要做的)

P1-4 + P1-3 都完成,P1-5 Analyzer 现在解锁(它依赖这两个)。可选:

- **P1-5 Analyzer**(推荐)— 现在可以直接 ParsedBook → LLM → BookAnalysis 跑通,**用户填了 API key 就能真跑**
- **P1-7 TTS**(独立)— Edge-TTS 合成 MP3,不依赖 P1-4/5/6
- **P1-6 Router + Script Gen** — 仍依赖 P1-5(Analyzer)

激进路线:P1-5 + P1-6 一起做,跳过 P1-7,先把"PDF → 脚本"链路打通看 prompt 质量,TTS 留到最后。

## 活跃的关键决策(已 settle)

- **基于 aitk 框架**: 沿用 aitk 全部 SOP
- **五层 Pipeline**: Parser → Analyzer → Style Router → Script Generator → TTS
- **5 种 SKILL**: 已实现 prompt(七段结构 + emotion 5 值)
- **LLM**: Anthropic 兼容层,已实现
- **Parser**: TXT/DOCX/MD 已实现;PDF 走 `mineru` CLI subprocess(包外部依赖,**用户按需安装**)
- **PDF**: MinerU 3.1.0,**License 已从 AGPL 改为 MinerU Open Source License**(基于 Apache 2.0,商业友好,ADR 0002 信息基本对)
- **TTS**: Edge-TTS(zh-CN-YunyangNeural)— 待实现
- **License**: MIT
- **EPUB**: 推迟到 Phase 2
- **代码布局**: 顶层 flat
- **Python**: 3.12 + 清华镜像
- **章节切分约定**:H1 是书名 / H2(MD)+ Heading 1(DOCX)+ "第X章" 关键字(TXT)= 章节边界

## 用户已明确的约束

1. ✅ 完全免费 + 保证质量
2. ✅ 上传 GitHub(项目名 `bookvoice`)
3. ✅ License 干净(MIT)
4. ✅ 内存友好(< 4GB 峰值目标)
5. ✅ 后续可能商业化
6. ✅ 中文优先

## 阻塞项

无。

## 重要的最近变更

- **2026-05-24**: P1-3 Parser 完成(TXT/DOCX/MD 真实跑通,PDF 走 mineru CLI 已 mock 验证)
- **2026-05-24**: 发现 MinerU 3.x License 已从 AGPL 改为 MinerU Open Source License(基于 Apache 2.0)
- **2026-05-24**: P1-2 五种 SKILL prompt + analyzer prompt 完成,468 行
- **2026-05-24**: P1-4 LLM 抽象层完成,26/26 测试通过
- **2026-05-24**: 锁定 Python 版本为 3.12;3.14+ 的 wheel 兼容性问题已记入 techContext.md
- **2026-05-23**: P1-1 脚手架完成

## 历史背景(给新对话 agent 看的)

- P0-1 ~ P0-4: 在 `B:\CODE\CC\aitk\` 构建了 aitk 框架 v1
- P0-5: 把 BookVoice 实例化到 aitk
- P1-1: 代码脚手架(24 文件)
- P1-2: SKILL Prompt 模板(468 行)
- P1-3: Parser(本次,260 行实现 + 200 行测试)
- P1-4: LLM 抽象层
- P1-5 / P1-7: 接下来,P1-5 现可真跑(LLM + Parser 双就位)
