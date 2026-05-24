# 0008 - Gradio Web UI(Phase 1 MVP)+ 抽 core/pipeline.py

- **Status**: Accepted
- **Date**: 2026-05-24
- **Deciders**: 用户 + Claude(architect)

## Context and Problem Statement

P1 MVP 收官后,用户明确提出"应用 UI 控制台,让用户根据情况自行配置语音模型 / LLM",且追加"几乎是个产品了"的最终形态期望(全能 Dashboard,含偏好持久化、历史、状态仪表盘)。

但一口气做到底 1-2 周风险太高,经 pm 拆分,本 ADR 仅锁定 **Phase 1 MVP**(预计 2-3 天):

1. **新增 Gradio Web UI**:用户可在浏览器拖拽上传书籍、动态切 TTS / LLM provider 与 voice、一键生成有声音频
2. **解决两个隐含问题**:
   - 当前 `cli.py` 内的五层调用逻辑没有抽象层,Web UI 不能直接复用 — 必须抽出
   - `core/tts_providers/PROVIDERS` 表只有 `default_voice`,UI 无法做 voice 下拉 — 必须扩展

不在本 ADR 范围:Phase 2(偏好持久化、API key 安全存储)、Phase 3(历史 / 队列 / 仪表盘)— 独立 feature 决策。

## Decision Drivers

- ✅ **AGENTS.md 5.1**:不破坏五层 Pipeline 边界 — Web 与 CLI 都必须通过统一抽象层调五层
- ✅ **AGENTS.md 5.3**:业务代码不直接 import LLM / TTS SDK
- ✅ **CLI 行为零变化**(requirements 边界 21):`python cli.py -i ... -o ...` 的 flag、stdout、退出码、错误文案与 P1 完全一致
- ✅ **license 干净**(ADR 0004):仅引入 MIT/Apache/BSD 依赖
- ✅ **零业务代码改动接新 provider**:本 feature 落地后,Phase 3 接豆包 / Qwen3-TTS 只需在 `PROVIDERS` 表添一行 + 实现一个 provider 类
- ✅ **<4GB 内存约束**(projectbrief.md):Gradio 基线开销 ~200MB 可接受,与 MinerU 解析峰值(2-4GB)同期不冲突
- ✅ **后续可商业化**:无 AGPL 风险,所有依赖兼容 MIT 项目重新分发

## Considered Options

### A. UI 栈选型

1. **Gradio**(5.x,Apache-2.0)— Python only,零前端构建,自带 SSE 长连接队列,生态最适合本场景
2. **Streamlit**(Apache-2.0)— 类似 Gradio 但 reactive 编程模型,长任务进度回调相对不友好
3. **Flask / FastAPI + 自写前端**(MIT)— 完全可控但前端要写 HTML/JS/CSS,违反"零前端构建链"约束
4. **Textual TUI**(MIT)— 终端界面,非技术用户(浏览器用户)进入门槛仍高
5. **Reflex / Solara / Mesop** 等新晋 Python UI 框架 — 生态弱,长期维护风险

### B. CLI 与 Web 共享五层调用的抽象方式

1. **抽 `core/pipeline.py`,CLI 改薄壳**(选中)— 五层调用代码 DRY 到一处,Web 与 CLI 都调它
2. **Web 复制 CLI 的五层调用代码**— 违反 AGENTS.md 边界 22("不在 Web 层重写五层 Pipeline 业务逻辑")
3. **不抽,Web 直接 import 五层模块自己串**— 等价于选项 2,违规

### C. TTS Voice UI 数据源

1. **扩展 `TTSProviderConfig.available_voices: tuple[str, ...]`,Edge 列 5 个 / CosyVoice 列 8 个**(选中)
2. **UI 只显示 `default_voice` 单项(只读)**— 违背 user story 2 的横向对比
3. **UI 给文本输入框让用户填任意 voice ID**— 错填率高,与"非技术用户"目标矛盾

### D. Progress 集成方式

1. **sync generator + `gr.Progress` 参数注入**(选中)— Gradio 5.x 推荐路径,稳定
2. **线程 + 状态字典轮询**— 代码复杂、线程异常处理棘手
3. **不做 progress**— 长任务(120-180s)用户以为卡死

### E. API key 注入方式

1. **显式参数传 `LLM(api_key=...)` / `synthesize(api_key=...)`**(选中)— 现有 API 已支持,零副作用
2. **`os.environ` 临时注入再 unset**— 线程不安全,跨任务污染

## Decision Outcome

**Chosen options**:

- **UI 栈**:**Gradio 5.x**(锁版本 `>=5,<6`)
- **抽象**:**抽 `core/pipeline.py::run`,作为 sync generator,yield 每层完成事件;`cli.py` 改为消费 generator 的薄壳**
- **TTS Voice**:**`TTSProviderConfig` 加 `available_voices` 字段**,Edge 5 个 + CosyVoice 8 个
- **Progress**:**sync generator + `gr.Progress` 注入**
- **API key**:**显式参数注入,绝不动 `os.environ`**

### 具体策略

1. **新增 `web.py`**(仓库根目录,~200 行)— Gradio Blocks UI + handler 函数 + click 启动参数(`--host` / `--port` / `--no-browser`)。顶部 `load_dotenv()` 与 cli.py 对齐。`demo.launch()` 之前必须 `demo.queue()` 启用 SSE。

2. **新增 `core/pipeline.py`**(~80 行) — `PipelineRequest` / `PipelineEvent` / `PipelineResult` 三个 dataclass + `run(request) → Iterator[PipelineEvent | PipelineResult]` generator。串联五层 + LLM 构造(timeout=180)+ 错误透传 + TTS 失败时旁路写 `output_path.with_suffix(".script.json")` 后 raise。

3. **微改 `core/tts_providers/__init__.py`**(+5-8 行) — 给 `TTSProviderConfig` 加 `available_voices: tuple[str, ...] = ()` 默认值。Edge 列 `zh-CN-YunyangNeural / XiaoxiaoNeural / YunxiNeural / YunjianNeural / XiaoyiNeural`;CosyVoice 列 SiliconFlow 8 个预置音色(`alex` / `anna` / `bella` / `benjamin` / `charles` / `claire` / `david` / `diana`,加 `FunAudioLLM/CosyVoice2-0.5B:` 前缀)。

4. **重构 `cli.py`**(净减 ~30 行) — 把 5 个 `_run_step` 嵌套 lambda 替换为 `for evt in pipeline.run(request)` 循环消费 + rich console 渲染。**所有 click 选项、stdout 格式、退出码、错误文案与 P1 完全一致**。P1 12 个 CLI 测试改 patch 点(`core.analyzer.analyze` → `core.pipeline.run`),断言不变。

5. **新增测试**:`tests/test_pipeline.py`(8 个 mock 五层)+ `tests/test_web.py`(10 个 mock pipeline)。

6. **依赖**:`requirements.txt` 加 `gradio>=5,<6`。其余间接依赖(fastapi / uvicorn / starlette / pydantic v2 / python-multipart 等)由 gradio 拉入,全部 MIT/BSD/Apache。

### 理由

- **Gradio 优于 Streamlit**:
  - Gradio 5.x 是为 LLM / 多模态长任务设计,**sync generator + `gr.Progress` 是官方文档第一推荐路径**(WebSearch 调研:Streaming Outputs / Progress Bars guide)
  - `gr.queue()` + SSE 是开箱即用,长任务(120-180s)不会被浏览器 keepalive 超时
  - 生态:HuggingFace 全栈支持,5.x 已稳定一年(`#11285` / `#11400` / `#13134` 等 progress 相关 fix 已合并)
  - Streamlit 的 reactive 模型对"按钮触发长任务并实时报告 5 个阶段进度"支持需要 `st.empty()` 反复刷,代码量与 Gradio 接近但 progress API 不如 gr.Progress 优雅

- **抽 `core/pipeline.py` 必要**:
  - 若不抽:Web 必须在 web.py 重复一遍"构造 LLM → 调 5 层 → 错误分类",违反 AGENTS.md 边界 22 与 DRY
  - 抽出后:**未来加 Layer 6(如背景音乐混音 / SRT 生成)只改 pipeline.py 一处,CLI 与 Web 同时享受**
  - "不改 cli.py" 的语义辨析:**严格理解为"对外行为 + flag 不变",内部薄壳重构是允许且必要的**。本 ADR 显式记录此辨析,免后人质疑

- **`available_voices` 字段加在 PROVIDERS 表**:
  - 配置数据集中,CLI 未来加 `--list-voices` 子命令也读这里
  - 加字段不减字段,**P2-TTS-1 的 25+ 测试零回归**
  - Edge 选 5 个常用中文 voice(微软文档列出几百个,精挑覆盖男声 / 女声 / 沉稳 / 活泼 / 严肃 5 个特征),CosyVoice 选 SiliconFlow 官方 8 个预置(固定不增不减)

- **API key 显式参数**:
  - `LLM(api_key=)`(P1-4 已实现)+ `synthesize(api_key=)`(P2-TTS-1 T6a 已实现)— 现成 API,本 feature 0 改动
  - 线程安全,跨任务零污染
  - 留空(空字符串 / 仅空格)→ `request.llm_api_key = None` → LLM 内部 `_resolve_api_key` fallback env,与 CLI 行为一致

### 正面后果

- ✅ **非技术用户首次可用**:浏览器拖拽上传,3 分钟出有声书,EARS 1-22 全覆盖
- ✅ **Provider 横向对比**:UI 上一键切 cosyvoice ↔ edge ↔ 未来豆包,voice 联动刷新,user story 2 满足
- ✅ **CLI 完全保留**:`python cli.py -i ... -o ...` flag 与 stdout 0 变化,user story 3 满足
- ✅ **DRY**:Web 与 CLI 共享一份五层调用代码,未来加 layer 改一处
- ✅ **错误处理统一**:`LLMConfigError` / `ParserError` / `AnalyzerError` / `ScriptGenError` / `TTSError` / `FFmpegNotFoundError` 五类异常的语义边界全在 pipeline.py,UI 与 CLI 都按统一类型分支
- ✅ **TTS 失败旁路对齐**:Web 与 CLI 都用 `output_path.with_suffix(".script.json")` 推导 fallback 路径,行为一致
- ✅ **License 干净**:gradio Apache-2.0,所有间接依赖 MIT/BSD/Apache,后续可商业化无障碍
- ✅ **Phase 2/3 扩展低门槛**:加偏好持久化 = 给 PipelineRequest 加序列化方法 + UI 加"保存默认值"按钮;加历史 = 给 PipelineResult 加 metadata 字段 + UI 加 list 组件

### 负面后果 / 取舍

- ❌ **代码量增加 ~350 行**:web.py 200 + pipeline.py 80 + 测试 270 + tts_providers/__init__.py 5-8 行 — 可接受,与 P2-TTS-1 同量级
- ❌ **新依赖 gradio + 间接 ~10 个**(fastapi/uvicorn/starlette/pydantic/python-multipart/...):安装包从 ~80MB 涨到 ~150MB,首次 `pip install` 慢一点。运行时基线内存 +200MB(对 8-16GB 用户机可接受)
- ❌ **cli.py 重构有回归风险**:P1 12 个 CLI 测试必须保持全绿。缓解:T1 任务先抽 pipeline 改 cli + 跑测试,再开始 web.py;tester 显式跑 `pytest tests/test_cli.py -v` 报告 12/12
- ❌ **Gradio 5.x → 6.x 升级 break**:Gradio 6.0 已发布,本 feature 锁 `<6` 避免自动升级。Phase 3 评估升级
- ❌ **长任务体验**:120-180s 进度条用户可能觉得久,但本 feature 不优化 LLM 速度(那是 P2-LLM 范围);UI 文案提示"长书 3-5 分钟"
- ❌ **Voice 跨 provider 不可移植**:切 provider voice 下拉重置,可能让用户疑惑。决策 6 加 helper 文字缓解,接受 ADR 0007 的不可移植性
- ❌ **MinerU 解析 100MB PDF 仍会让 UI 在 [1/5] Parser 阶段停留 5-10 分钟**:本 feature 不解决,EARS 6 已限 100MB,UI 文案提示首次需下载模型

## Pros and Cons of the Options

### A. UI 栈

#### 选项 1: Gradio(选中)
- ✅ Python only,零前端构建链
- ✅ Sync generator + `gr.Progress` 官方推荐,5.x 稳定
- ✅ `gr.queue()` 自带 SSE 长连接,长任务不超时
- ✅ Apache-2.0,license 干净
- ✅ HuggingFace 维护,5.x 已 LTS
- ❌ 主题定制能力中等(后期产品化阶段可能想换)
- ❌ 包尺寸大(~60-80MB wheel + 间接依赖)

#### 选项 2: Streamlit
- ✅ Python only,生态成熟
- ✅ Apache-2.0
- ❌ Reactive 模型对"按钮触发长任务 + 5 阶段 progress"需要 `st.empty()` 多次刷新,代码量略多
- ❌ 进度条 API(`st.progress`)不支持文字描述,比 `gr.Progress(frac, desc=...)` 弱
- ❌ SSE 等价机制需要额外配置

#### 选项 3: Flask / FastAPI + 自写前端
- ✅ 最大可控
- ❌ 前端要写 HTML/JS/CSS,违反约束
- ❌ 进度推送要自己实现 SSE / WebSocket

#### 选项 4: Textual TUI
- ✅ 极轻量
- ❌ 终端界面,与"非技术用户用浏览器"目标完全不符

#### 选项 5: Reflex / Solara / Mesop
- ✅ 比 Gradio 更新
- ❌ 生态弱,长期维护风险高,本项目不冒险

### B. CLI / Web 共享抽象

#### 选项 1: 抽 `core/pipeline.py`(选中)
- ✅ DRY,改一处两边生效
- ✅ 未来加 Layer 6 / 改错误处理只改一处
- ✅ 错误类型边界统一
- ❌ cli.py 内部重构,需要保证 12 个测试不破

#### 选项 2: Web 复制 CLI 的五层调用代码
- ❌ 违反 AGENTS.md 边界 22 / DRY
- ❌ 改一处要改两处,长期维护噩梦

#### 选项 3: 不抽,Web 直接 import 五层模块自己串
- 等价选项 2,同样违规

### C. TTS Voice UI 数据源

#### 选项 1: 扩展 `available_voices` 字段(选中)
- ✅ 配置数据集中,future-proof
- ✅ 加字段不减字段,P2-TTS-1 测试零回归
- ✅ CLI / Web 共享一份 voice 列表
- ❌ Edge 的 voice 列表是项目作者主观精选 5 个,不是完整列表(微软上百个)

#### 选项 2: UI 只显示 `default_voice` 单项
- ❌ 违背 user story 2 横向对比
- ❌ EARS 7 明确"下拉"

#### 选项 3: 文本输入框任意填
- ❌ 用户大小写 / 横线错填率高
- ❌ 与非技术用户目标矛盾

### D. Progress 集成

#### 选项 1: sync generator + `gr.Progress`(选中)
- ✅ Gradio 官方推荐
- ✅ Python 原生,零额外抽象
- ✅ Pipeline 也能给 CLI 用(generator 是双方共享形式)
- ❌ 需要每层 yield 事件,代码比"啥也不报"略多

#### 选项 2: 线程 + 轮询
- ❌ 线程异常处理棘手
- ❌ 状态字典 + 锁,代码复杂度翻倍
- ❌ Gradio async + Progress 历史有 bug(issue #5560)

#### 选项 3: 不做 progress
- ❌ 长任务用户体验差,以为卡死

### E. API key 注入

#### 选项 1: 显式参数(选中)
- ✅ 线程安全
- ✅ 现有 API 已支持(P1-4 / P2-TTS-1)
- ✅ 任务结束零副作用

#### 选项 2: `os.environ` 临时注入
- ❌ 多线程 / 队列扩展时跨任务污染
- ❌ 进程残留风险

## License 复核

| 包 | License | 决议 |
|---|---|---|
| `gradio` | Apache-2.0 | ✅ 兼容 MIT |
| `fastapi`(间接) | MIT | ✅ |
| `uvicorn`(间接) | BSD | ✅ |
| `starlette`(间接) | BSD | ✅ |
| `pydantic`(间接) | MIT | ✅ |
| `python-multipart`(间接) | Apache-2.0 | ✅ |
| `jinja2` / `markupsafe`(间接) | BSD | ✅ |
| `huggingface-hub`(间接) | Apache-2.0 | ✅(项目只用 gradio 的本地 launch,不调用 HF Hub 服务) |
| `safehttpx` / `groovy`(间接) | MIT / Apache | ✅ |
| `tomlkit` / `typer` / `aiofiles`(间接) | MIT | ✅ |

**结论**:全部满足 AGENTS.md 6 节(MIT/Apache-2.0/BSD/ISC/MPL-2.0 允许),无 AGPL / GPL 传染风险,商业化无障碍。

## Links

- **本 feature requirements**:`specs/web-dashboard/requirements.md`
- **本 feature design**:`specs/web-dashboard/design.md`
- **同构参考 ADR**:`decisions/0007-tts-multi-provider.md`(多 provider 抽象层范本)
- **同构参考 design**:`specs/tts-multi-provider/design.md`
- **被复用 ADR**:
  - `decisions/0004-mit-license-and-no-agpl.md`(license 政策)
  - `decisions/0005-edge-tts-gpl-not-tainted.md`(Edge-TTS 例外仍成立)
  - `decisions/0006-custom-llm-provider.md`(`LLM(api_key=)` 显式参数)
- **Gradio 资料**:
  - 主页 / 5.x 文档:https://www.gradio.app/
  - Progress API:https://www.gradio.app/docs/gradio/progress
  - Streaming Outputs guide:https://www.gradio.app/guides/streaming-outputs
  - Progress Bars guide:https://www.gradio.app/guides/progress-bars
  - Sharing Your App(queue / SSE):https://www.gradio.app/guides/sharing-your-app
  - 源码 / 许可:https://github.com/gradio-app/gradio(Apache-2.0)
