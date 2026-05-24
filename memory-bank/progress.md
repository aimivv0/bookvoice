# progress — BookVoice 进度追踪

> 实际完成什么、还剩什么、已知问题。**真实状态优先于乐观状态** —— "已完成"必须真的能跑通。

**最后更新**: 2026-05-24

---

## 路线图(高层)

| 阶段 | 状态 | 备注 |
|---|---|---|
| **P0-5** 接入 aitk 框架 | ✅ 完成 |  |
| **P1** MVP 开发 | 🔄 进行中 | P1-1 / P1-2 / P1-3 / P1-4 完成,剩 4 个 |
| **P2** 完整版 | ⏳ | 五种 SKILL + Web UI + EPUB |
| **P3** 增强部署 | ⏳ | Docker + SRT 字幕 + 优化 |

## 已完成 ✅

### 历史(2026-05-23 之前)

由 Kiro AI 完成:
- 全网调研(15+ 开源项目,5 篇论文,4 个商业产品)
- 架构设计(五层 Pipeline,五种 SKILL)
- 需求文档起草(4 份 md,现归档于 `docs/legacy/`)

### P0-5 完成(2026-05-23)

- ✅ 归档原 4 份 md 到 `docs/legacy/`
- ✅ 从 aitk 复制框架文件:`.claude/` `templates/` `specs/_template/` `decisions/_template.md` `.gitignore` `CLAUDE.local.md.example`
- ✅ 写 BookVoice 顶层文件:`README.md` `AGENTS.md` `CLAUDE.md`
- ✅ 写 memory-bank 六文件
- ✅ 写 5 个初始 ADR(0001-LLM / 0002-MinerU / 0003-Edge-TTS / 0004-MIT / 0005-GPL 澄清)

### P1-1 完成(2026-05-23)— 代码脚手架

- ✅ 顶层配置文件(5 个): `requirements.txt` / `requirements-dev.txt` / `config.yaml` / `.env.example` / `pyproject.toml`
- ✅ 顶层入口: `cli.py`(Click + Rich,五层 pipeline 未接入)
- ✅ `core/` 八个模块占位:
  - `__init__.py`(包级 docstring 标注五层)
  - `schemas.py`(**已完整实现** dataclass:`ParsedBook` / `Chapter` / `BookMetadata` / `BookAnalysis` / `Script` / `ScriptSection` / `LLMMessage` / `LLMResponse`)
  - `parser.py` / `analyzer.py` / `style_router.py` / `script_gen.py` / `tts_engine.py` / `llm.py`(全部 `NotImplementedError` 占位)
- ✅ `skills/` 五个 SKILL 占位:`storyteller` / `analyst` / `teacher` / `philosopher` / `narrator`(均导出 `SKILL_NAME` 常量)
- ✅ `prompts/` 目录(空,P1-2 填充)
- ✅ `tests/` + `tests/test_smoke.py`(7 个冒烟测试)+ `conftest.py`
- ✅ `.gitignore` 补:`tests/fixtures/` + Python 打包缓存目录

**已验证**:`core/` + `skills/` import 无外部依赖跑通;dataclass 可实例化;5 个 Layer 入口函数正确抛 `NotImplementedError`。
**未验证**:`cli.py` 因为依赖 `click` + `rich`,需 `pip install -r requirements.txt` 后才能跑;P1-1 不包含 deps 安装。

### P1-4 完成(2026-05-24)— LLM 抽象层

- ✅ `core/llm.py`(~190 行)
  - `LLM` 类:`__init__` 解析 provider/model/key/base_url + 实例化 `anthropic.Anthropic`
  - `chat()`:`LLMMessage` list → Anthropic API(自动提取 system role),返回 `LLMResponse` 含 token 数
  - `PROVIDERS` 表:`deepseek` / `glm` / `claude` 三家 base_url + api_key_env + default_model
  - `LLMError` / `LLMConfigError` 异常体系
  - `tenacity` 重试:1s→4s→16s 指数退避,仅对 `APIConnectionError` / `APITimeoutError` / `RateLimitError` / `InternalServerError` 重试
- ✅ `tests/test_llm.py`(16 个测试,**mock 不依赖真实 API**):
  - 配置错误:unknown_provider / missing_api_key / explicit_api_key_overrides_env
  - provider 路由:三家参数化 + override base_url + override model
  - chat 调用:返回 text/tokens / system 提取 / 多 system 拼接 / 显式 system 覆盖 / 无 system 时不传 / 参数透传
  - 重试:瞬时错误重试到成功 / 非重试错误立即抛
- ✅ **验证**:`pytest` 全套 **26/26 通过**(P1-1 smoke 10 + P1-4 16);`python cli.py --help` 跑通
- ✅ **环境**:`.venv` 用 Python 3.12.10 建好,装齐 P1-1 ~ P1-7 所需依赖(除 mineru,P1-3 时锁定)
- ✅ **techContext.md 更新**:补充 Python 版本约束(3.14+ wheel 兼容性)+ 清华镜像建议

**已验证**:`pytest` 全套 26/26 通过(从 0 重新建 venv → 装依赖 → 跑测试)。
**未验证**:**真实 API 调用未跑过**(用户尚未填 `.env`)。但 mock 测试覆盖了 chat 协议、system 提取、retry 三个关键路径。

### P1-2 完成(2026-05-24)— SKILL Prompt 模板

- ✅ `prompts/analyzer.txt`(63 行)— Layer 2 用:文本 + 元数据 → BookAnalysis JSON
  - 类型识别 (9 种 book_type 枚举 + confidence)
  - 内容提炼 (summary / core_themes / key_insights / quotes)
  - 结构定位 (key_chapters)
- ✅ 五种 SKILL prompt(各 77-91 行,共 405 行):
  - `storyteller.txt` — 小说,钩子→背景→情节→人物→主题→金句→收获
  - `analyst.txt`(作为模板) — 商业/科普,问题→论点→框架→案例→对比→行动→总结
  - `teacher.txt` — 工具书/技术,学习目标→概念→步骤→误区→例子→进阶→路径
  - `philosopher.txt` — 哲学,问题→背景→观点→对比→反思→应用→开放
  - `narrator.txt` — 历史/传记,时代→人物→转折→背景→评价→启示→遗产
- ✅ 占位符约定:通用 9 个(`{book_title}` `{book_author}` `{book_type}` `{summary}` `{core_themes}` `{key_insights}` `{quotes}` `{duration_min}` `{target_words}`)+ analyzer 多 `{book_content}`
- ✅ Prompt 风格共通:JSON 输出严格、中文标点、纯口播 text、emotion 5 值枚举、字数约束 `±15%` 含七段分配建议
- ✅ `tests/test_prompts.py`(28 个测试):
  - 文件存在 + 非空 (6)
  - 占位符语法正确 (`format_map` 不抛错,JSON `{{}}` 正确转义) (6)
  - 必需占位符全 (5)
  - book_content 占位 (1)
  - JSON 输出指引 (5)
  - emotion 枚举完整 (5)
- ✅ 移除 `prompts/.gitkeep`

**已验证**:`pytest` 全套 **54/54 通过**(P1-1 smoke 10 + P1-4 16 + P1-2 28)。
**未验证**:**真实 LLM 产出脚本的质量**(没 API key 跑不了,且没有自动评估基线)。后续 P1-6 跑通端到端后人工评估再迭代 prompt。

### P1-3 完成(2026-05-24)— Parser (Layer 1)

- ✅ `core/parser.py`(~260 行)— 统一 `parse(path) → ParsedBook` 入口,按后缀分派
  - **TXT**:编码 fallback(utf-8 / utf-8-sig / gbk / gb18030 / utf-16);中文章节启发式(`第X章` `第X回` `Chapter X`,Unicode 数字 + 阿拉伯数字)
  - **DOCX**:`python-docx`,按 `Heading 1` / `Heading 2` 切章,提取 `core_properties.title` / `author`
  - **MD/.markdown**:正则切 `H1`/`H2`,H1 当书名
  - **PDF**:`subprocess.run(["mineru", "-p", input, "-o", tmp, "-b", "pipeline"])`,读输出 markdown 后复用 MD 切章
  - 异常:`ParserError` 基类 / `UnsupportedFormatError` / `MinerUNotInstalledError`(带友好安装提示)
  - 字数:中文字符 + 英文单词近似
- ✅ `tests/test_parser.py`(18 个测试):
  - 错误路径 3:文件不存在 / 是目录 / 不支持后缀
  - TXT 5:utf8 多章 / 无章节单章兜底 / GBK 编码 / 中文"第X回" / 英文 "Chapter X"
  - MD 3:H1+H2 切分 / 无 heading 兜底 / `.markdown` 后缀
  - DOCX 2:带 Heading / 无 Heading 回落 stem
  - PDF 4(**全 mock mineru CLI**):成功路径 / 命令缺失 / 非 0 退出 / 无 md 输出
  - 字数 1
- ✅ 顺手更新 `test_smoke.py`:从"占位入口"列表移除 `core.parser.parse`(已实现)

**已验证**:`pytest` 全套 **71/71 通过**(smoke 9 + LLM 16 + prompts 28 + parser 18)。TXT/DOCX/MD 真实文件解析跑通(测试用 tmp_path 生成 fixture)。
**未验证**:**真实 PDF 经 mineru CLI 解析未跑过**(mineru 包未装,1-2GB 模型未下);但 mock 已覆盖完整调用链。装好 mineru + 1 个真实 PDF fixture 即可端到端验证。


## 进行中 🔄

(无,等待启动 P1-5 / P1-7)

## 待办 ⏳

### P1 MVP 剩余 4 个任务

| 任务 | 依赖 | 建议顺序 |
|---|---|---|
| [P1-5] Analyzer | P1-3 + P1-4 ✅ | **1**(现已解锁,可真跑 — 用户有 API key 时) |
| [P1-7] TTS | P1-1 | **2**(独立,可随时做) |
| [P1-6] Router + Script Gen | P1-2 + P1-4 + P1-5 | **3** |
| [P1-8] CLI 端到端 | 前 4 个 | **4** |

### Phase 2 / 3(展望)

- 五种 SKILL 全部高质量
- Gradio Web UI
- EPUB 解析(license 兼容方案)
- 双人对话模式(可选)
- 背景音乐混音
- Docker 化
- 云端部署

## 已知问题 / 待澄清

- ⚠️ **EPUB 支持推迟**: ebooklib 是 AGPL-3,Phase 2 重新评估替代方案
- ⚠️ **MinerU 首次运行需联网下载 ~1-2GB 模型**: 需在 docs 与首次运行 UI 提示
- ⚠️ **`mineru` 包名待 P1-3 时锁定**:requirements.txt 已注释占位
- ⚠️ **Edge-TTS GPL-3 客户端**: 见 ADR 0005,仅外部调用不传染
- ❓ **测试用书**: 至少 1 本小说 + 1 本商业书做基准,目前没现成测试集
- ❓ **质量判定标准**: 怎么自动评估生成脚本"好不好"?目前只能人工

## 度量(当前)

- BookVoice 文件数: **51**(原 49 + P1-3 新增 `core/parser.py` 重写 + `tests/test_parser.py`,小改 `test_smoke.py`)
- 代码行数: **~1900**(脚手架 600 + LLM 400 + prompt 468 + parser 460)
- 测试覆盖: **71 个测试**(smoke 9 + LLM 16 + prompts 28 + parser 18),全部通过
- 测试用书: 0 真实书籍(全用 tmp_path 生成的 fixture)
- 完成度估计: P1 ~50%(8 个完成 4 个,且都是核心层)
