# web-dashboard — Requirements

**Status**: Approved
**Owner**: pm(主对话)
**Priority**: P1(MVP 范围),后续 phase 进 P2 候选
**Created**: 2026-05-24

> 用户原话(2026-05-24):"我觉得这个模型的配置可以在后续进行选择,比如你可以写个UI控制台,用户根据情况自行配置语音模型,可以免费也可以收费的那种。" 后续追加 "几乎是个产品了" — 即用户期望的最终形态是带历史 / 持久化 / 状态仪表盘的全能 Dashboard。

---

## 背景与目标

当前 BookVoice 只有 `python cli.py` 入口,非技术用户无法使用;且 TTS / LLM provider 切换都要改 `.env` 或敲命令行参数,体验差。本 feature 提供 **Gradio Web UI**,让用户在浏览器里上传书籍、可视化切换 provider 与 voice、一键生成有声音频。

**目标用户**:
- 非技术用户(不会命令行,但能装 Python 与运行命令)
- 想横向对比不同 TTS provider/voice 听感的所有用户(免费 Edge / 付费 CosyVoice / 未来豆包 / Qwen3-TTS)

## Phase 拆分(本 feature 只交付 Phase 1)

用户对最终形态的描述是"全能 Dashboard"。一口气做到底 1-2 周风险太高,**本 feature 只承诺 Phase 1 MVP(预计 2-3 天)**,Phase 2/3 作为后续独立 feature:

| Phase | 范围 | 状态 |
|---|---|---|
| **Phase 1(本 feature)** | 单次工作流:上传 → 配置 → 跑 → 听 → 下载。**无历史、无偏好持久化、关掉浏览器丢配置**。 | 本 requirements 覆盖 |
| Phase 2(后续 feature) | 偏好持久化(`.bookvoice/preferences.json`)+ API key 安全存储 + 默认值记忆 | 不在本 feature 范围 |
| Phase 3(后续 feature) | 历史记录浏览 + 重跑 + 状态仪表盘 + 多任务队列 + 统计 | 不在本 feature 范围 |

> 进 Phase 2 的前提:Phase 1 跑通且用户用过一段时间,确认这是真痛点。

---

## 用户故事

### 故事 1 — 非技术用户(主要)

作为**不会用命令行的中文知识工作者**,我希望**在浏览器里上传一本 PDF,点几下就能拿到一段中文有声解读 MP3**,以便**通勤路上听书,而不必折腾终端、`.env` 与 Python 参数**。

### 故事 2 — Provider 横向对比用户

作为**关注 TTS 听感的早期用户**,我希望**在同一个页面上方便地切换 TTS provider(Edge / CosyVoice / 未来豆包)与 voice,并填入对应的 API key**,以便**横向对比哪一家最自然,而不必反复改 `.env` 与重启**。

### 故事 3 — 进阶用户(可选 LLM 调参)

作为**已经在用 `cli.py` 的进阶用户**,我希望**Web UI 也能切换 LLM provider(deepseek / glm / claude / custom 中转站)与 skill / duration**,以便**复用我熟悉的命令行能力,而不必只有一种"自动模式"**。

---

## 验收标准(EARS 语法)

> 范围说明:以下条目**只覆盖 Phase 1 MVP**。"边界"一节明确列出推迟到 Phase 2/3 的能力。

### A. 启动入口

1. 当用户在仓库根目录运行 `python web.py` 时,系统应当启动 Gradio 服务并默认监听 `127.0.0.1:7860`。
2. 当 Gradio 服务启动成功时,系统应当自动在系统默认浏览器打开 Web UI 页面(等价于 `gr.Blocks().launch(inbrowser=True)`)。
3. 当用户运行 `python web.py --help` 时,系统应当打印至少 `--host` `--port` `--no-browser` 三个可选参数说明(端口被占用时用户能改)。

### B. 上传

4. 当用户拖入或点击上传 `.pdf` / `.txt` / `.md` / `.markdown` / `.docx` 文件时,系统应当接受该文件并显示文件名与大小。
5. 当用户上传上述五种扩展名以外的文件时,系统应当在 UI 上显示红色错误提示"暂不支持该格式,当前支持 .pdf / .txt / .md / .docx",并禁用"开始生成"按钮。
6. 当用户上传单个文件大小超过 100 MB 时,系统应当显示红色错误提示并禁用"开始生成"按钮(防止误传巨型文件 OOM)。

### C. 配置面板

7. 当 UI 加载完成时,系统应当在配置面板渲染下列控件:
   - **TTS provider** 下拉:选项从 `core.tts_providers.PROVIDERS` 表动态读取(当前为 `edge` / `cosyvoice`)
   - **TTS voice** 下拉:**联动 TTS provider**,切换 provider 时刷新 voice 选项(provider 的 `default_voice` 必须在列表中且为默认值)
   - **LLM provider** 下拉:选项从 `core.llm.PROVIDERS` 表动态读取(`deepseek` / `glm` / `claude` / `custom`),默认值取 `BOOKVOICE_LLM_PROVIDER` 或 `deepseek`
   - **Skill** 下拉:`auto` + 五种(`storyteller` / `analyst` / `teacher` / `philosopher` / `narrator`),默认 `auto`
   - **Duration** 滑块:范围 15-60 分钟,默认 30,步长 5
   - **API key** 输入框(类型 `password`,内容不回显):一个用于 LLM、一个用于 TTS。**留空时回退到 `.env` 已配的环境变量**。

8. 当用户切换 TTS provider 下拉时,系统应当根据新 provider 的 `default_voice` 与候选 voice 列表刷新 voice 下拉,且默认选中 `default_voice`。

9. 当用户在 API key 输入框填入值并触发"开始生成"时,系统应当**仅在本次任务调用中**把该 key 作为参数传给底层 `LLM(...)` / TTS provider,**不写入 `.env` 文件、不写入磁盘、不写入 Gradio 会话之外的持久化存储**。

10. 当用户选择的 TTS provider 是 `cosyvoice` 且 API key 输入框为空且环境变量 `SILICONFLOW_API_KEY` 也未设置时,系统应当在"开始生成"按钮按下前显示红色错误提示"CosyVoice 需要 SiliconFlow API key,请在下方输入或在 .env 中配置"。

### D. 运行 + 进度

11. 当用户点击"开始生成"按钮时,系统应当依次执行五层 Pipeline(Parser → Analyzer → Style Router → Script Generator → TTS,或在"只生成脚本"开关下跳过 TTS),并通过 `gr.Progress` 或等效组件实时更新当前所在层与已用时(精度 ≤ 1s)。

12. 当某一层(尤其 Analyzer / Script Gen / TTS)执行时,系统应当**不阻塞其他 UI 控件的渲染**(进度回调在后台执行,用户能看到旋转/进度条)。

13. 当任务正在运行时,系统应当**禁用**"开始生成"按钮,防止重复触发并发任务(MVP 单任务,Phase 3 才做队列)。

14. 当任务运行成功后,系统应当解禁"开始生成"按钮,允许用户改配置后再次运行。

### E. 结果展示

15. 当 TTS 合成成功后,系统应当在结果区域渲染:
    - **`gr.Audio` 内嵌播放器**(可直接在浏览器播放 MP3)
    - **下载按钮**(`gr.File` 或 Audio 自带下载,文件名建议 `<原文件 stem>.mp3`)
    - **Script JSON 折叠面板**(展开后可见 sections / words / duration_estimate,等价于 `--no-tts` 输出的内容)

16. 当用户勾选"只生成脚本不合成 TTS"复选框并运行时,系统应当跳过 Layer 5,只在结果区域展示 Script JSON(无 Audio 播放器),并提供 `script.json` 下载按钮。

### F. 错误处理

17. 当 LLM 配置错误(`LLMConfigError`)发生时,系统应当在 UI 上显示红色提示"LLM 配置错误: <e>",**不暴露 Python stacktrace**。

18. 当 Parser 错误(`ParserError` 含子类 `UnsupportedFormatError` / `MinerUNotInstalledError`)发生时,系统应当显示对应的友好提示(MinerU 未装时给出 `pip install mineru` 提示链接)。

19. 当 Analyzer / Script Generator 抛出对应错误(`AnalyzerError` / `ScriptGenError`)时,系统应当显示红色提示且**保留用户当前配置不重置**。

20. 当 TTS 合成失败(`TTSError` / `FFmpegNotFoundError`)时,系统应当显示红色错误提示**并把已生成的 Script JSON 作为下载链接展示**(等价于 `cli.py` 中 `.script.json` 旁路保存的行为)。

### G. CLI 共存

21. 当 Web UI 运行时,系统应当**不修改 `cli.py` 的任何调用方式**,`python cli.py -i ... -o ...` 必须继续可用。

22. 当本 feature 需要复用 cli 已有的五层调用顺序时,系统应当通过**共享的 `core/` 层模块**(已有的 `parse` / `analyze` / `route` / `script_generate` / `synthesize`)实现,**不允许 Web 层重写五层 Pipeline 业务逻辑**(可以新增一个 `core/pipeline.py` 顶层函数封装顺序,但属于 design 阶段决策)。

---

## 边界(不做什么)

- ❌ **不做偏好持久化**:关掉浏览器后 provider / voice / API key 选择全部丢失。下次打开回到默认值。(留 Phase 2)
- ❌ **不做历史记录**:每次生成是一次性的,不在 UI 里列出"过去生成过哪些 MP3"。用户要保留就自己下载。(留 Phase 3)
- ❌ **不做 API key 安全存储**:Phase 1 的 API key 输入框只在内存里活一次任务的生命周期。不加密、不落盘、不挂钥匙串。(留 Phase 2)
- ❌ **不做多任务并行 / 队列**:同一时刻只跑一个任务。运行中按钮禁用。(留 Phase 3)
- ❌ **不做云端部署**:只支持 `localhost`,不集成 Gradio Share / HuggingFace Spaces 一键部署。(用户当前需求是单机自用)
- ❌ **不做用户认证 / 多账号**:单机本地工具,不加登录。
- ❌ **不改 `cli.py`**:Web 与 CLI 并存,共享 `core/` 业务层。CLI 的任何 flag / 行为不动。
- ❌ **不重新实现五层 Pipeline**:必须复用 `core/parser.py` / `core/analyzer.py` / `core/style_router.py` / `core/script_gen.py` / `core/tts_engine.py` 现有接口。如需共享调用顺序,在 `core/pipeline.py` 抽顶层函数(design 阶段定)。
- ❌ **不做 emotion → SSML 映射 / 背景音乐 / 字幕**:这些是 P2-TTS-2+ 与 Phase 3 的事。
- ❌ **不做 Streamlit / Flask / FastAPI / React** 等其他 UI 栈:已拍板 Gradio。
- ❌ **不做单段试听**:用户不能在跑全本前先听 5 秒 voice 样本。(Phase 2 / 3 候选)

---

## 依赖

### 必须新增

- **`gradio` (>=5.0,<6)** — Apache-2.0,符合 BookVoice license 政策(AGENTS.md 6 节)。需 architect 在 ADR 里复核版本与依赖树。
- **顶层入口 `web.py`** — 仓库根目录新增,与 `cli.py` 平级。

### 必须复用(零业务逻辑改动)

- `core/parser.py::parse`
- `core/analyzer.py::analyze`
- `core/style_router.py::route`
- `core/script_gen.py::generate`
- `core/tts_engine.py::synthesize`
- `core/llm.py::LLM` + `core/llm.py::PROVIDERS`(让 UI 动态列 LLM provider)
- `core/tts_providers/__init__.py::PROVIDERS`(让 UI 动态列 TTS provider 与每家的 `default_voice`)
- `core/schemas.py` 全部 dataclass(结果区域序列化)

### 不依赖

- 不依赖任何前端构建链(无 npm / webpack / React)
- 不依赖网络(除用户配置的 LLM / TTS API 自身)
- 不依赖 `.bookvoice/` 用户配置目录(那是 Phase 2)

---

## 开放问题(留给 architect / design 阶段)

> 全部已在 `specs/web-dashboard/design.md` 的「5. 关键决策」回答。下面每条标注对应的决策编号。

- ✅ **Gradio progress 与五层调用的集成方式** → 已解决:见 design.md 决策 1(sync generator + `gr.Progress` 注入,Gradio 5.x 官方推荐路径)
- ✅ **是否抽 `core/pipeline.py`** → 已解决:见 design.md 决策 2(**抽**,cli.py 改薄壳消费 generator。"不改 cli.py" 语义辨析为"对外行为 + flag 不变",内部薄壳重构允许)
- ✅ **API key 注入方式** → 已解决:见 design.md 决策 3(显式参数 `LLM(api_key=)` / `synthesize(api_key=)`,**不动 `os.environ`**;现有 API 已支持)
- ✅ **TTS voice 候选列表怎么列** → 已解决:见 design.md 决策 4(**扩展 `TTSProviderConfig.available_voices`**;Edge 5 个常用中文 voice,CosyVoice 8 个 SiliconFlow 预置音色;加字段不减字段,P2-TTS-1 测试零回归)
- ✅ **`--no-tts` 在 UI 上的形态** → 已解决:见 design.md 决策 5(配置面板复选框 + TTS 失败旁路由 pipeline 自己写)
- ✅ **Gradio 启动时 .env 加载时机** → 已解决:见 design.md 决策 6(`web.py` 顶部 `load_dotenv()`,与 cli.py 对齐)
- ✅ **是否需要在 `pyproject.toml` 加 console_scripts** → 已解决:见 design.md 决策 7(MVP 不加,直接 `python web.py`,与 cli.py 现状一致;Phase 3 发包时一起加)
- ✅ **额外**:Gradio `.queue()` 强制开启 → design.md 决策 8(必须启用,长任务靠 SSE 避免浏览器 keepalive 超时)

---

## 关联资料

- `cli.py` — 当前 CLI 入口,Web 必须复用其调用方式
- `core/llm.py::PROVIDERS` — LLM provider 表(下拉数据源)
- `core/tts_providers/__init__.py::PROVIDERS` — TTS provider 表(下拉数据源)
- `memory-bank/projectbrief.md` — 内存峰值 < 4GB 约束(Gradio 默认行为应满足)
- `memory-bank/activeContext.md` — Phase 2 候选清单(本 feature 是 UI 候选项的 Phase 1)
- `decisions/0004-license-mit.md` — license 政策(gradio Apache-2.0 兼容)
- `decisions/0005-edge-tts-gpl-not-tainted.md` — 现有 GPL-3 客户端的处理方式参考

---

## 交付物清单(Phase 1)

- `web.py` 顶层入口(架构 + 实现见 design)
- 可能新增的 `core/pipeline.py`(open question,design 阶段定)
- `requirements.txt` 加 `gradio>=5,<6`
- `tests/test_web.py`(对应 EARS A-G 的 mock 测试,真实 UI 交互测试在 design 阶段定)
- ADR `decisions/NNNN-gradio-ui.md`(license 复核 + 选型理由)
- `README.md` 加"Web UI 用法"小节(`python web.py`)
