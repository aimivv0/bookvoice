# progress — BookVoice 进度追踪

> 实际完成什么、还剩什么、已知问题。**真实状态优先于乐观状态** —— "已完成"必须真的能跑通。

**最后更新**: 2026-05-25

---

## 路线图(高层)

| 阶段 | 状态 | 备注 |
|---|---|---|
| **P0-5** 接入 aitk 框架 | ✅ 完成 |  |
| **P1** MVP 开发 | ✅ **完成** | 五层 Pipeline + CLI 端到端跑通，212 测试通过 |
| **P2-TTS-1** tts-multi-provider | ✅ **完成** | CosyVoice 已移除，Edge-TTS 为唯一内置 TTS |
| **P2-UI-1/2** web-dashboard | ✅ **完成（已升级）** | Gradio → FastAPI + 自定义 HTML/CSS/JS |
| **P2-CORE-1** MapReduce + 引擎简化 + UI 改版 | ✅ **完成** |  |
| **P2-UI-3** UI 控制面板全面升级 | ✅ **完成** | 元数据预览 + 笔记 + 播客 + 历史 + 模型检测等 11 项 |
| **P2** 完整版（其他） | ⏳ | 配置持久化 + Prompt 字数 + 并发 Map |
| **P3** 增强部署 | ⏳ | Docker + SRT 字幕 + 优化 |

## 已完成 ✅

### P2-UI-3 — UI 控制面板全面升级（2026-05-25）🎉

- ✅ **元数据预览**：`/api/parse-preview` 端点，上传即显示书名/作者/字数/章节数/格式/出版日期
  - `BookMetadata` 新增 `pub_date` / `publisher` / `author_nationality` 字段
- ✅ **读书笔记输出**（`output_type` 选择器：audio | notes | both | podcast）
  - 新建 `core/notes_gen.py`：`generate_notes()` → Markdown 字符串
  - 新建 `prompts/notes.txt`：结构化笔记（核心问题→全书地图→核心论点→概念→叙事→金句→批判→行动）
- ✅ **播客对话模式**（`output_type=podcast`）
  - 新建 `prompts/podcast.txt`：双主播脚本（小南=host_a / 小东=host_b）
  - `ScriptSection.speaker` 新字段；`synthesize()` 新增 `voice_map` 参数
  - `script_gen.generate_podcast()` 新函数
- ✅ **保存路径管理**：`/api/save-path` GET/POST + `/api/folder-dialog` POST（PowerShell/tkinter）
- ✅ **主题升级**（6 个主题）：新增 `aurora` 极光主题；所有主题加 `--bg-pattern` CSS 变量
- ✅ **处理耗时显示**：进度卡片实时计时器 + 完成后显示"耗时 X 分 X 秒"
- ✅ **上传历史记录**：`output/.history.json`（最多 100 条）；`/api/history` GET/DELETE；可折叠历史面板
- ✅ **TTS 音色扩展**：Edge-TTS 从 5 扩展到 28 个音色；`/api/tts-voices` 端点；播客双主播分别选音色
- ✅ **模型自动检测**：`/api/fetch-models` POST；UI「获取模型」按钮 → 下拉框替代文本输入
- ✅ **暂停/停止任务**：`PipelineRequest.cancel_event`（threading.Event）；`/api/job/{id}/cancel` POST
- ✅ **工具提示 + ENV 预设**：悬浮 tooltip；`/api/env-status` 检查 .env 变量；绿色 ENV ✓ 标记
- ✅ **测试**：212 通过，0 失败（test_pipeline +1 修改，test_tts_providers_voices +1 修改）

**已验证**：212 测试全过。
**未验证**：真实书籍全流程；播客双声道效果；「仅笔记」模式笔记质量。

### P2-CORE-1 — MapReduce + 引擎简化 + UI 大改版（2026-05-24）🎉

- ✅ **MapReduce 分析器**：`core/analyzer.py` 完整重构
  - 短书（≤ 50k 字）：单次调用（原路径不变）
  - 长书：`_chunk_book` 贪婪打包章节（≤ 8000 字/块，≤ 30 块）→ `_map_chunks` 逐块 LLM → `_reduce` 汇总
  - 新 prompt：`prompts/analyzer_map.txt`
- ✅ **TTS 简化**：删除 CosyVoice，`DEFAULT_PROVIDER = "edge"`，`tts_engine.py` 无 fallback 逻辑
- ✅ **UI 大改版**：Gradio 完全替换为 FastAPI + 纯 HTML/CSS/JS
  - `web.py`：FastAPI app，SSE 实时进度流，JobState 内存管理
  - `static/index.html`：拖拽上传、流水线进度、音频播放器
  - `static/style.css`：深色主题（accent: #7c3aed），响应式
  - `static/app.js`：EventSource SSE，无框架依赖
- ✅ **依赖**：`requirements.txt` 替换 gradio → fastapi/uvicorn/multipart/aiofiles
- ✅ **测试**：212 通过，0 失败（删 cosyvoice 测试，重写 analyzer/engine/web 测试）

**已验证**：212 测试全过；FastAPI TestClient 验证 HTML/CSS/JS/API 均正常返回。
**未验证**：真实书籍全流程（需填入真实 LLM API key 运行）；MapReduce 在大书上的实际效果。

## 已完成 ✅

### Web UI 全面改版(2026-05-24)— P2-UI-2 🎉

- ✅ **load_dotenv 修复**:`cli.py` + `web.py` 改用 `override=True`,系统环境空值不再遮蔽 `.env` 里的真实 key
- ✅ **DeepSeek API 直连验证**:CLI 端到端 99s，DeepSeek + Edge-TTS → 2.5MB MP3 正常输出
- ✅ **LLM 模式重构**:`gr.Radio` 两档 — DeepSeek（预置）/ 自定义中转站（base_url + model + key）
- ✅ **时长去限制**:去掉 15-60 硬限制，新增"自动适配内容"模式（按 `word_count // 3000` 估算，clamp 5-90 min）
- ✅ **M4A 章节导出**:pydub 拼接时追踪段落毫秒时间戳 → `ffmetadata` → `ffmpeg -codec:a aac` → M4A，VLC/Finder 可跳读
- ✅ **EPUB 解析**:纯 stdlib（zipfile + html.parser + xml.etree），无新依赖，规避 ebooklib AGPL
- ✅ **`core/pipeline.py`**:PipelineRequest 新增 `llm_base_url` / `llm_model` / `output_format`，`duration_min` 改 `int | None`
- ✅ **`core/tts_engine.py`**:新增 `_build_ffmetadata` / `_export_m4a_with_chapters`，`synthesize()` 新增 `output_format` 参数
- ✅ **`core/parser.py`**:新增 `_HTMLTextExtractor` + `_strip_html` + `_parse_epub()`，EPUB 加入 `SUPPORTED_FORMATS`
- ✅ **UI 标签**:`gr.Audio(label="生成音频")` 消除"试听"歧义
- ✅ **测试零回归**:238 通过 + 1 deselected（更新 test_web.py 适配新签名）

**已验证**: DeepSeek 直连 CLI 99s 出 2.5MB MP3；`pytest` 238/238 通过。
**未验证**: CosyVoice 真实调用（T10）；M4A 章节在播放器中实际跳读体验。

---

### web-dashboard 完成(2026-05-24)— P2-UI-1 Gradio Web Dashboard 🎉

- ✅ **spec + ADR**:
  - `specs/web-dashboard/{requirements,design,tasks}.md` 已全部完成并标记 `Done`
  - `decisions/0008-gradio-web-ui.md` 落地 Gradio + shared pipeline 方案
- ✅ **共享 pipeline 抽象**:
  - 新增 `core/pipeline.py`:`PipelineRequest` / `PipelineEvent` / `PipelineResult` + `run(request)` generator
  - CLI 与 Web 共用五层顺序,`--no-tts` 与 TTS 失败 `.script.json` fallback 在这里统一处理
- ✅ **Web UI 入口**:
  - 新增 `web.py`,`python web.py` 启动 Gradio Dashboard
  - `web.py --help` 支持 `--host` / `--port` / `--no-browser`
  - 上传 `.pdf/.txt/.md/.markdown/.docx` + 100MB 限制
  - TTS provider / voice 联动,LLM/TTS key 临时注入,留空回退 `.env`
  - `gr.Progress` 展示 `[1/5]` 到 `[5/5]` 五层进度
  - `no_tts` 只产 JSON;TTS 失败仍提供 `.script.json` 下载
- ✅ **TTS voice 列表化**:
  - `core/tts_providers/__init__.py` 新增 `available_voices`
  - Edge 5 个中文 voice;CosyVoice 8 个预置 voice
- ✅ **CLI 零行为回归**:
  - `cli.py` 改为消费 `pipeline.run`,现有调用方式不变
- ✅ **测试**:新增 **40** 个测试,总数提升到 **238 通过 + 1 deselected**
  - `tests/test_tts_providers_voices.py` 5
  - `tests/test_pipeline.py` 8
  - `tests/test_web.py` 27

**已验证**:
- `.\.venv\Scripts\python.exe -m pytest` → `238 passed, 1 deselected`
- `.\.venv\Scripts\python.exe web.py --help` → `--host / --port / --no-browser` 三个参数可用

**未验证**:
- 本次未重新打开浏览器做人肉回归;若要复验 UI 手感,直接 `python web.py`

### tts-multi-provider 完成(2026-05-24)— P2-TTS-1 代码闭环 🎉

10 个 commit(`83e5da2` spec/ADR + 9 个 code commit),五层 Pipeline 的 Layer 5 升级为多 provider 抽象。

- ✅ **spec + ADR**(`83e5da2`):
  - `specs/tts-multi-provider/requirements.md`(Approved):19 条 EARS 验收 + 8 条边界
  - `specs/tts-multi-provider/design.md`(Approved):架构图 + 5 文件模块拆分 + 8 个关键决策 + 6 个已知风险
  - `specs/tts-multi-provider/tasks.md`(Approved):12 task 拆分
  - `decisions/0007-tts-multi-provider.md`(Accepted):provider 选 CosyVoice 2;架构选 B+C(PROVIDERS 表 + Provider 类 + Protocol)
- ✅ **`core/tts_providers/` 子包**(T1-T5,4 文件):
  - `__init__.py`(T2 `5693e87`):`TTSProviderConfig` 数据类 + `PROVIDERS` 表(edge + cosyvoice)+ `DEFAULT_PROVIDER = "cosyvoice"`
  - `base.py`(T3 `0dbc7b2`):`TTSProvider` Protocol(@runtime_checkable)+ `TTSError`/`TTSConfigError`/`FFmpegNotFoundError` 异常体系 + `get_retryable_exceptions(protocol)` 工厂
  - `edge.py`(T4 `733205c`):`EdgeProvider` 类(P1 `_synthesize_section` + `_edge_tts_save` 逻辑迁过来,单一职责)
  - `cosyvoice.py`(T5 `f09e517`):`CosyVoiceProvider` 类。openai SDK + `httpx.Client(trust_env=False)`(沿用 P1 Windows 代理坑修复模式)+ `with_streaming_response.create` + `stream_to_file`
- ✅ **`core/tts_engine.py` 重构**(T6a `99ee9c4`,110 → 280 行):
  - 新签名:`synthesize(script, output_path, *, provider=None, voice=None, api_key=None, base_url=None, max_retries=3, timeout_sec=120.0)`
  - `_resolve_provider` / `_resolve_voice` / `_resolve_api_key` / `_resolve_base_url`(与 `core/llm.py` 同构)
  - `_maybe_fallback_to_edge`:**隐式默认 cosyvoice + 缺 key → 静默 fallback edge + stderr warning**;**显式指定 cosyvoice + 缺 key → 抛 TTSConfigError**
  - tenacity 顶层 retry(stop=3, wait=1→4→16),错误包装含 provider 名 + 段号
  - **保留** `DEFAULT_VOICE` / `TTSError` / `FFmpegNotFoundError` 向后兼容 import
- ✅ **CLI 升级**(T7 `5361551`):`cli.py` 加 `--tts-provider [cosyvoice|edge]` + `--voice` 默认从 `DEFAULT_VOICE` 改为 `None`(让 synthesize 内 resolve)
- ✅ **配置**(T8 `790b1df`):`.env.example` 加 `SILICONFLOW_API_KEY` / `SILICONFLOW_BASE_URL` / `BOOKVOICE_TTS_PROVIDER` 注释块;`config.yaml` `tts.provider` 加 cosyvoice + 注释说明 yaml 字段当前未被代码读(P1 遗留,留 future)
- ✅ **集成测试占位**(T9 `96caf41`):`tests/integration/test_tts_cosyvoice_live.py` 用 `pytest.mark.live` + `skipif SILICONFLOW_API_KEY` 不在;`pyproject.toml` 加 `addopts = "-ra --strict-markers -m 'not live'"` 与 markers 注册。默认 `pytest` 排除 live,`pytest -m live` 触发真实调用
- ✅ **测试**:`pytest` 全套 **198 个通过 + 1 deselected**(150 P1 + 48 新)
  - `test_tts_providers_config.py` 7 / `test_tts_providers_base.py` 9
  - `test_edge_provider.py` 5 / `test_cosyvoice_provider.py` 7
  - `test_tts_engine.py` 重写到 25(P1 8 个全保留 + 17 新)
  - `test_cli.py` 加 3(共 15)
  - `tests/integration/test_tts_cosyvoice_live.py` 1(deselected)

**已验证**:
- mock 测试全过(150→198 + 1 live deselected)
- 向后兼容:`from core.tts_engine import TTSError, FFmpegNotFoundError, DEFAULT_VOICE, synthesize` 全部 OK
- `python cli.py --help` 显示新 `--tts-provider` 选项
- 用固定脚本 `output/cli_test.json` 成功生成 `output/edge_smoke_from_script.mp3`(3.35 MB,877.91s),说明真实 Edge-TTS 基线路径可用

**未验证**:
- **真实 cosyvoice 调用(T10 待做)**:用户尝试注册 SiliconFlow 遇邮箱问题(.xyz/Gmail 不被接受),建议改手机号/QQ/163 注册或微信扫码。拿到 key 后:`python cli.py -i tests/fixtures/demo_book.txt -o output/cosyvoice_smoke.mp3 --tts-provider cosyvoice --duration 15` + edge 版对比,听一耳朵
- **完整 CLI 复跑稳定性**:2026-05-24 重新跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/edge_smoke.mp3 --tts-provider edge --duration 15` 时,Layer 4 `Script Generator` 命中上游 `custom` LLM 中转 `Cloudflare 524`;当前更稳的对比方式是复用固定脚本 `output/cli_test.json`
- CosyVoice 中文音色实际听感(design 风险 1)
- MP3 帧边界 click 噪音(design 风险 2)
- `with_streaming_response` 在 SiliconFlow 端的兼容性(design 风险 6)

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


### P1-5 完成(2026-05-24)— Analyzer (Layer 2)

- ✅ `core/analyzer.py`(~180 行)— `analyze(book, llm=None) → BookAnalysis`
  - 短书(< 50k 字)走单次:全文 + 章节标题填 `prompts/analyzer.txt` → LLM
  - 长书走"抽样截断":前几章塞满 ~22.5k 字 + 末章 ~7.5k 字 + 中间标 `[... 中间章节略 ...]`;MapReduce 完整版留 P2
  - JSON 解析容错:剥 code fence(```json``` / 纯```)、剥前后多余文本(找 `{` `}` 边界)
  - 字段校验:`book_type` 不在枚举回落 `general`;`confidence` clip 到 [0, 1];列表过滤非法值
  - 异常:`AnalyzerError`
- ✅ `tests/test_analyzer.py`(17 个测试,**全 mock LLM**):
  - 短书正常路径 / 占位符填充 / 默认 title/author
  - 长书抽样 + 末章保留 + prompt 字数压制
  - JSON 容错:code fence / 纯```/ 前后文本
  - book_type 兜底 / confidence clip 高低/非数字 / 缺失字段默认空 / key_chapters 过滤
  - 错误:非 JSON / JSON 数组

### P1-6 完成(2026-05-24)— Style Router + Script Generator (Layer 3 + 4)

- ✅ `core/style_router.py`(~50 行)— `route(analysis) → SkillName`
  - 字典映射:fiction→storyteller / business+science→analyst / practical+tech→teacher / philosophy→philosopher / history+biography→narrator / general→analyst
  - `confidence < 0.6` 走默认 analyst,不调 LLM
- ✅ `core/script_gen.py`(~180 行)— `generate(analysis, metadata, skill, duration_min, llm=None) → Script`
  - `importlib.import_module("skills.<name>")` 动态加载 skill 模块取 `PROMPT_FILE`
  - 占位符:title/author/type/summary/themes/insights/quotes/duration_min/target_words(=`duration × 280`)
  - 列表用 `- xxx` bullets,空列表回落 `(无)`
  - JSON 解析 → `ScriptSection` list;`emotion` 不在枚举回落 `neutral`;`pause_ms` clip [0, 2000]
  - 时长估算:每段 char_count / 280 × 60 秒;脚本总时长 = 段时长 + pause
  - 异常:`ScriptGenError`(未知 SKILL / 非 JSON / 缺 sections / 空 sections)
- ✅ `skills/*.py` 五个简化为元数据常量:`SKILL_NAME` / `PROMPT_FILE` / `SECTION_TITLES`(七段标题元组)。**核心解读规则全部在 prompt 里**(AGENTS.md 5.2)
- ✅ `tests/test_style_router.py`(14 个测试):8 种 book_type 各自映射 + 低置信度兜底 + 自定义阈值/默认
- ✅ `tests/test_script_gen.py`(21 个测试,**全 mock LLM**):
  - 5 种 skill 各自加载对应 prompt(spy prompt 首行特征字符串)
  - 占位符填充全面 / 空列表兜底 / target_words 随 duration 缩放
  - 7-section 构造 / duration_estimate 计算 / total_words 与总时长求和
  - JSON 容错:code fence / 前后文本
  - 字段校验:emotion 兜底 / pause clip / 空 text 段过滤 / 默认 title/author
  - 错误:未知 SKILL / 非 JSON / 缺 sections / 全空过滤后空数组
- ✅ Smoke test:移除 analyzer/style_router/script_gen 占位检查,只剩 `tts_engine.synthesize`

**已验证**:`pytest` 全套 **120/120 通过**(smoke 6 + LLM 16 + prompts 28 + parser 18 + analyzer 17 + style_router 14 + script_gen 21)。
**未验证**:**真实 LLM 调用未跑过**(用户尚未填 `.env` 里的 LLM key)。但 mock 覆盖了 5 种 skill prompt 加载 + 占位符填充 + JSON 容错 + 字段校验全部关键路径。装好 key 后即可端到端跑 PDF→脚本。


### Custom Provider 完成(2026-05-24)— OpenAI 兼容中转站接入

- ✅ `decisions/0006-custom-llm-provider.md`(ADR)
- ✅ `core/llm.py` 重构:
  - `ProviderConfig` 新增 `protocol: Literal["anthropic", "openai"]`
  - `PROVIDERS` 表加 `custom` provider(protocol="openai",base_url/model 默认 None)
  - `LLM.__init__` 新增 `_resolve_model` / `_resolve_api_key` / `_resolve_base_url`
  - custom provider 从 env 读 `BOOKVOICE_LLM_BASE_URL` / `_API_KEY` / `_MODEL`,缺一即报 `LLMConfigError`
  - `chat()` 按 protocol 分派 `_build_anthropic_call` / `_build_openai_call`
  - `_to_openai_messages`:OpenAI 把 system 保留在 messages 数组,override 替换原始 system
  - `_parse_openai_response`:提 `choices[0].message.content` 与 `usage.prompt_tokens/completion_tokens`
  - `_retryable_exceptions(protocol)` 按协议返回对应 SDK 的异常类型
- ✅ `requirements.txt` 加 `openai>=1.50`(已装 2.38.0)
- ✅ `.env.example` 加 `BOOKVOICE_LLM_BASE_URL/API_KEY/MODEL` 注释块
- ✅ `config.yaml` `provider` 选项加 `custom`
- ✅ `tests/test_llm.py` 加 10 个 custom 用例:
  - 配置错误 3:缺 base_url / 缺 model / 缺 api_key
  - 客户端构造 2:env 解析 / 显式参数覆盖
  - chat 5:返回 text+tokens / system 留 messages / system override / temperature+max_tokens / 重试瞬时错误

**已验证**:全套 **130/130 通过**(原 120 + custom 10)。三家内置 provider 0 回归。
**未验证**:**真实中转站调用未跑过**(用户尚未填 `.env`)。但 mock 覆盖了 openai SDK 调用协议、消息格式、响应解析、配置错误、重试全部关键路径。


### P1-8 完成(2026-05-24)— CLI 端到端 🎉 P1 MVP 收官

- ✅ `cli.py`(~250 行)— 串联五层 Pipeline
  - click 选项:`-i/--input` `-o/--output`(必填)、`--skill auto|<name>` `--duration 15-60` `--provider` `--voice` `--no-tts` `--version` `-h`
  - dotenv 自动加载 `.env`,provider 从 BOOKVOICE_LLM_PROVIDER 兜底
  - LLM timeout 加到 180s(默认 60s 不够 ScriptGen 长输出,实测中转站常 >60s)
  - rich console:五层逐层 `[N/5] Layer... 12.3s` + 关键指标(book_type/conf/sections/words)
  - 错误统一 `click.ClickException` 退出码 1,LLM 配置错误 / Parser / Analyzer / ScriptGen / TTS 都有友好包装
  - **TTS 失败兜底**:把 Script 保存到 `output.with_suffix(".script.json")`,方便用户后续单独合成
  - `--no-tts`:跳过 TTS,把 Script dataclass 序列化为 JSON
- ✅ `tests/test_cli.py`(12 个测试,用 `click.testing.CliRunner` mock 五层):
  - 基本:--help / 缺 input 报错 / 不存在 input 报错
  - happy path:五层都被调用一次 / MP3 落盘
  - --skill 显式跳过 router / --duration 传递 / --voice 传 TTS / --provider 覆盖 env
  - --no-tts 落 JSON / LLM 配置错误友好 / TTS 失败保存 .script.json / Parser 错误友好
- ✅ `tests/fixtures/demo_book.txt`:深度工作题材 mini 假书,~352 字(放 gitignored 的 tests/fixtures/)

**真实端到端验证**:
- `python cli.py -i tests/fixtures/demo_book.txt -o output/cli_test.json --no-tts --duration 15`
- 总耗时 128.2s(Parser 0s + Analyzer 15.3s + Router 0s + ScriptGen 112.9s)
- Script 字数 4625 / 目标 4200(**误差 +10%**,远好于 dryrun 的 +100%。长脚本 LLM 字数控制更准)
- Router 自动选 practical → teacher,符合预期

**P1 MVP 收官**:五层 Pipeline 全部实现,CLI 端到端跑通,**150/150 测试通过**,可以用任意 TXT/MD/DOCX/PDF 出有声音频(PDF 需用户装 mineru)。


### P1-7 完成(2026-05-24)— TTS Engine (Layer 5)

- ✅ `core/tts_engine.py`(~110 行)— `synthesize(script, output_path, voice=...) → Path`
  - 每段独立调 Edge-TTS(zh-CN-YunyangNeural 默认)合成到 tmp MP3
  - pydub 加 `pause_before_ms` / `pause_after_ms` 静音 → 串联 → 导出 MP3
  - 异常:`TTSError`(空 sections / 单段失败包装并标段号);`FFmpegNotFoundError`(pydub 报 FileNotFoundError 时友好提示装 ffmpeg)
  - `_edge_tts_save` 异步包装,`synthesize` 对外同步(asyncio.run 内嵌)
  - emotion 字段当前不映射 SSML(Edge-TTS 中文 voice SSML 支持有限,P2 再加)
- ✅ `tests/test_tts_engine.py`(8 个测试,mock edge_tts.Communicate):
  - 单段合成 / 多段顺序保持 / voice 透传
  - 父目录自动创建
  - pause_after_ms 影响总时长(±200ms 容差) / pause_before+after 双向验证
  - 空 sections 抛 TTSError / 选择性单段失败标段号
  - 整个文件 `pytest.skipif(shutil.which("ffmpeg") is None)`,无 ffmpeg 环境跳过
- ✅ `scripts/dryrun.py` 加 `--tts` / `--voice` flag:跑完 ScriptGen 顺手合成 MP3 到 `output/dryrun.mp3`
- ✅ `tests/test_smoke.py`:把"Layer 入口占位"测试换成"五层全实现"健康检查

**真实验证**(2026-05-24):
- 用 deepseek-v3.2 跑 2 分钟脚本生成 + TTS → `output/dryrun.mp3` 999KB,实际时长 4.3 分钟(字数超标问题持续)
- 总耗时 85.8 秒(LLM ~59s + TTS 26.6s),Edge-TTS 完全免费
- 用户人耳验证音频质量(本次记忆)

**已验证**:Edge-TTS API 真实调用 + pydub 拼接 + MP3 写盘端到端跑通。
**未验证**:Edge-TTS 长脚本(>10 分钟)的稳定性 / 非中文文本的 voice fallback。



- ✅ `scripts/dryrun.py`(~150 行)— 端到端 dryrun 工具
  - 构造 ~500 字 mini 假书(深度工作题材),不依赖真实 PDF
  - 跑 Analyzer → Router → ScriptGen 全链路,打印 LLM 真实输出
  - 加载 `.env`,显示 provider/model/duration,各阶段计时
  - 用法:`python scripts/dryrun.py [--duration N] [--skill auto|<name>]`
- ✅ `core/llm.py` 修复 Windows 系统代理干扰
  - 新增 `_build_http_client(timeout_sec)`:返回 `httpx.Client(trust_env=False)`
  - anthropic / openai 两路客户端构造时都注入此 http_client
  - 原因:Windows `urllib.request.getproxies()` 会从注册表读到本地代理工具的端口(Clash/V2Ray 常见 127.0.0.1:10888),httpx/openai SDK 默认 trust_env=True 会用它去走代理,导致 SSL 握手失败。即使 env 变量是干净的也会触发。
- ✅ 真实链路验证(中转站 openclawroot.com + 模型 deepseek-v3.2):
  - Analyzer 17.1s:`practical` 类型 0.95 置信度,5 主题 / 5 洞察 / 6 金句,完整中文输出
  - Router:practical → teacher(完全符合 mapping)
  - Script Gen 48.8s:7 段,口语化,有反差案例(小张 vs 小李),有可落地动作
  - **质量瑕疵**:字数严重超标(目标 840 字实际 1673 字 ≈ 6 分钟);中文标点混用("'") — 留 P2 优化
- ✅ 中转站模型名差异坑记入 activeContext.md:OpenAI 官方模型名在中转站可能不存在,需 `GET /v1/models` 列实际权限

**已验证**:端到端跑通真实 LLM,产出可读、有结构、可落地的中文解读脚本(67.5 秒,deepseek-v3.2 单次调用成本 < ¥0.05 量级)。
**未验证**:真实 PDF 解析端到端(mineru 未装);TTS 合成(P1-7 待做)。

## 待办 ⏳

### P1 MVP

**✅ 全部完成**(8/8)。`python cli.py -i book.txt -o out.mp3` 端到端跑通。

### Phase 2 候选(按用户最新反馈排优先级)

- **Web UI Phase 3 / 配置中心**:偏好持久化(`.bookvoice/preferences.json`) + API key 安全存储 + 默认值记忆。P2-UI-2 已把单次工作流全部做完，下一步是把"临时输入"升级成"可记忆配置"
- **TTS 升级 P2**(可选):接豆包 Seed-TTS 2.0 / Qwen3-TTS。本 feature 抽象层已开好扩展点，加新 provider = 新建一个 `core/tts_providers/<name>.py` + PROVIDERS 表加一行
- **Prompt 字数控制强化**:短脚本超标 100%，长脚本 +10%（可接受）
- **真实 PDF 端到端验证**(MinerU 未跑真实大书)
- **长书 MapReduce 完整实现**(当前 Analyzer 抽样截断)
- **emotion → CosyVoice 情感参数映射**(CosyVoice 2 据说支持 `<|endofprompt|>` 控制情感，本 feature 显式未做)
- **config.yaml 真正生效**:当前 cli.py 不读 yaml（P1 遗留），可能并入 UI 控制台 feature 一起做

### Phase 3(展望)

- 背景音乐混音 / SRT 字幕
- Docker 化
- 双人对话模式
- GitHub Release / 云端部署

## 已知问题 / 待澄清

- ⚠️ **MinerU 首次运行需联网下载 ~1-2GB 模型**: 需在 docs 与首次运行 UI 提示
- ⚠️ **`mineru` 包名待 P1-3 时锁定**:requirements.txt 已注释占位
- ⚠️ **Edge-TTS GPL-3 客户端**: 见 ADR 0005,仅外部调用不传染
- ⚠️ **Analyzer 长书简化版**: 抽样可能丢中间章节关键信息;MapReduce 完整版留 P2 优化
- ❓ **测试用书**: 至少 1 本小说 + 1 本商业书做基准,目前没现成测试集
- ❓ **质量判定标准**: 怎么自动评估生成脚本"好不好"?目前只能人工

## 度量(当前)

- BookVoice 文件数: **91**(含 `web.py` / `core/pipeline.py` / `tests/test_pipeline.py` / `tests/test_web.py` / `tests/test_tts_providers_voices.py` / `decisions/0008-gradio-web-ui.md` 等 web-dashboard 交付物)
- 代码行数: **~6000**(P1 + P2-TTS-1 + P2-UI-1 + P2-UI-2；含 Web UI / pipeline / parser EPUB / tts M4A / 新测试)
- 测试覆盖: **238 个测试 + 1 deselected**(P2-UI-2 测试零回归；覆盖 voices 5 + pipeline 8 + web 27 等)
- 测试用书: 1 真实 mini 假书(`tests/fixtures/demo_book.txt`，352 字)
- **真实链路验证**: ✅ DeepSeek 直连 + Edge-TTS CLI 端到端 99s 2.5MB MP3；✅ CLI `--no-tts` 模式 128.2s；✅ 固定脚本 Edge 基线 `output/edge_smoke_from_script.mp3`；✅ Web UI 命令入口 / handler / 测试闭环；**CosyVoice 真实调用待 T10**
- 完成度估计: **P1 100%**(8/8)；**P2-TTS-1 代码 100% + 真实试听约 50%**(Edge 基线已出，CosyVoice 等用户 key)；**P2-UI-1 100%**；**P2-UI-2 100%**
