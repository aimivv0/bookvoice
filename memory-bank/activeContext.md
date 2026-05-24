# activeContext — 当前焦点

> **这是最重要的文件。** 切换对话 / 重启会话后,agent 必须读完本文件才知道"上次停在哪、现在该做什么"。

**最后更新**: 2026-05-24
**当前阶段**: **P1 MVP 收官 🎉** — 五层 Pipeline + CLI 端到端跑通

---

## 现在在做什么

✅ **P1-5 Analyzer + P1-6 Style Router & Script Generator 完成**(Layer 2 / 3 / 4)。

- ✅ `core/analyzer.py`(~180 行):
  - `analyze(book, llm=None) → BookAnalysis`,默认按环境变量构造 LLM
  - 短书(< 50k 字)走单次:全文 + 章节标题填 `prompts/analyzer.txt`
  - 长书走"抽样截断":前几章塞满 ~22.5k 字配额 + 末章保留 ~7.5k 字 + 中间标 `[... 中间章节略 ...]`,MapReduce 完整版留 P2
  - JSON 解析:容错 code fence(```json``` / 纯```)+ 前后多余文本(找 `{` `}` 边界)
  - 字段校验:`book_type` 不在枚举 → `general`;`confidence` clip 到 [0, 1];列表过滤非法值
  - 异常:`AnalyzerError`
- ✅ `core/style_router.py`(~50 行):
  - `route(analysis, *, default_skill, confidence_threshold) → SkillName`
  - 字典映射:fiction→storyteller / business+science→analyst / practical+tech→teacher / philosophy→philosopher / history+biography→narrator / general→analyst
  - `confidence < 0.6` 走默认 analyst
  - 不调 LLM
- ✅ `core/script_gen.py`(~180 行):
  - `generate(analysis, metadata, skill, duration_min, llm=None) → Script`
  - 按 skill 名 `importlib.import_module("skills.<name>")` 取 `PROMPT_FILE`
  - 占位符填充:title/author/type/summary/themes/insights/quotes/duration_min/target_words(=`duration × 280`)
  - 列表用 `- xxx` bullets,空列表回落 `(无)`
  - JSON 解析 → `ScriptSection` list;`emotion` 不在枚举 → `neutral`;`pause_ms` clip 到 [0, 2000]
  - 时长估算:每段 char_count / 280 × 60 秒;脚本总时长 = 段时长之和 + pause 之和
  - 异常:`ScriptGenError`
- ✅ `skills/*.py` 五个简化为元数据常量:`SKILL_NAME` / `PROMPT_FILE` / `SECTION_TITLES`(七段标题元组)
- ✅ 新增 `tests/test_analyzer.py` 17 + `tests/test_style_router.py` 14 + `tests/test_script_gen.py` 21,**全 mock LLM**
- ✅ Smoke test:从占位检查移除 analyzer/style_router/script_gen,只剩 `tts_engine.synthesize`

**验证**:`pytest` 全套 **120/120 通过**(smoke 6 + LLM 16 + prompts 28 + parser 18 + analyzer 17 + style_router 14 + script_gen 21)。
**未验证**:**真实 LLM 调用未跑过**(用户 `.env` 没填 key)。但 mock 测试覆盖:5 种 skill 加载 + 占位符填充 + JSON 容错 + 字段校验 + 异常路径。装好 key 即可端到端跑 PDF→脚本。

## 下一步(立即要做的)

P1-5 + P1-6 完成,剩 2 个 P1 任务:

- **P1-7 TTS**(独立,推荐先做)— Edge-TTS 合成 MP3,与 Script 接入。**不依赖其他层**,可立即开工
- **P1-8 CLI 端到端** — 串起 Parser → Analyzer → Router → ScriptGen → TTS,需要真实 LLM API key 才能完整验证

激进路线:P1-7 完成后,只剩 P1-8 端到端拼接。**用户提供 LLM key 后**可跑通真实书籍 → MP3。

## 活跃的关键决策(已 settle)

- **基于 aitk 框架**: 沿用 aitk 全部 SOP
- **五层 Pipeline**: Parser → Analyzer → Style Router → Script Generator → TTS
- **5 种 SKILL**: prompt + 元数据常量已实现,**全部解读逻辑在 prompt 里**(AGENTS.md 5.2)
- **LLM**: Anthropic 兼容层(三家内置)+ OpenAI 兼容(custom provider,中转站,ADR 0006)
- **Parser**: TXT/DOCX/MD/PDF(mineru)已实现
- **Analyzer**: 短书单次 / 长书抽样,MapReduce 留 P2
- **Style Router**: 字典 + threshold,不调 LLM
- **Script Generator**: 按 skill 加载 prompt + 占位符填充 + JSON 解析 + 时长估算
- **TTS**: Edge-TTS(zh-CN-YunyangNeural)— 待实现
- **License**: MIT
- **EPUB**: 推迟到 Phase 2
- **代码布局**: 顶层 flat
- **Python**: 3.12 + 清华镜像
- **章节切分约定**:H1 是书名 / H2(MD)+ Heading 1(DOCX)+ "第X章" 关键字(TXT)= 章节边界
- **中文语速**:280 字/分钟(estimate duration 用)

## 用户已明确的约束

1. ✅ 完全免费 + 保证质量
2. ✅ 上传 GitHub(项目名 `bookvoice`)
3. ✅ License 干净(MIT)
4. ✅ 内存友好(< 4GB 峰值目标)
5. ✅ 后续可能商业化
6. ✅ 中文优先

## 阻塞项

无(但 P1-8 端到端验证需要 LLM API key,**用户已用 deepseek-v3.2 跑通 dryrun**;真实 PDF 端到端还需要装 mineru)。

## 已知质量问题(待 P2 处理)

- **Script 字数控制弱**:目标 3 分钟(840 字)的脚本实际生成 1673 字 ≈ 6 分钟。prompt 写"严格控制 ±15%"但 deepseek-v3.2 不遵守。可能修复:收紧 max_tokens / 重写 prompt 硬约束 / 后处理 LLM 调用要求压缩
- **标点格式不严格**:LLM 偶尔混用西文 / 半角标点,影响 TTS 念稿停顿自然度

## 重要的最近变更

- **2026-05-24**: **P1-8 CLI 完成,P1 MVP 全部收官 🎉**。`cli.py` 串联五层 + click + rich + dotenv 自动加载 + 友好错误处理。LLM timeout 加大到 180s(默认 60s 不够长脚本)。`--no-tts` 落 JSON。TTS 失败时保存 .script.json 旁路。新增 12 个 CLI 测试(全 mock),总测试 150/150。**真实 TXT → 15min 脚本端到端跑通**(无 TTS 128s),Script 字数控制 +10% 远好于短脚本(+100%)。
- **2026-05-24**: **P1-7 TTS 完成,五层 Pipeline 真实端到端跑通**。`core/tts_engine.py` 用 Edge-TTS(zh-CN-YunyangNeural)逐段合成 + pydub 加 pause 静音 + 拼接 → MP3。`scripts/dryrun.py --tts` 跑出 4.3 分钟音频(目标 2 分钟,字数超标问题继续存在)。TTS 单段对外 Microsoft Edge TTS,emotion 暂不映射 SSML(留 P2)。
- **2026-05-24**: **真实 LLM 链路首次跑通**(deepseek-v3.2 via openclawroot.com 中转站)。`scripts/dryrun.py` 端到端验证 Analyzer→Router→ScriptGen,67.5 秒产出 7 段中文解读脚本。质量评估:类型识别 0.95 准确;Insights/Quotes 贴合原文;Script 口语化、有反差例子、可落地动作 ✅。**已知瑕疵**:字数控制 prompt 失效(目标 3 分钟 840 字,实际 1673 字 ≈ 6 分钟),需 P2 强化约束。
- **2026-05-24**: **Windows 系统代理坑修复**。`core/llm.py` 给 anthropic/openai 客户端注入 `httpx.Client(trust_env=False)`,跳过 Windows 注册表里的本地代理(常见 Clash/V2Ray 端口),否则 SSL 握手会失败。即使 env 变量干净,`urllib.request.getproxies()` 仍会从注册表读取代理。
- **2026-05-24**: **中转站模型名因站而异**。`gpt-4o-mini` / `deepseek-chat` 这些 OpenAI 官方名在某些中转站不存在;`GET /v1/models` 列实际权限,选其中支持的(此用户中转站走 `deepseek-v3.2`)。
- **2026-05-24**: 加入 custom provider 支持 OpenAI 兼容中转站(ADR 0006)。`core/llm.py` 重构,按 protocol(anthropic/openai)分派 SDK。`.env.example` 加 `BOOKVOICE_LLM_BASE_URL/API_KEY/MODEL`。tests 增加 10 个 custom 用例,全套 130/130 通过。
- **2026-05-24**: P1-5 Analyzer + P1-6 Router & Script Gen 完成。
- **2026-05-24**: 项目 git init,首次 commit `923732e`(P1-1~P1-4)
- **2026-05-24**: P1-3 Parser 完成(TXT/DOCX/MD 真实跑通,PDF 走 mineru CLI 已 mock 验证)
- **2026-05-24**: 发现 MinerU 3.x License 已从 AGPL 改为 MinerU Open Source License(基于 Apache 2.0)
- **2026-05-24**: P1-2 五种 SKILL prompt + analyzer prompt 完成,468 行
- **2026-05-24**: P1-4 LLM 抽象层完成
- **2026-05-23**: P1-1 脚手架完成

## 历史背景(给新对话 agent 看的)

- P0-1 ~ P0-4: 在 `B:\CODE\CC\aitk\` 构建了 aitk 框架 v1
- P0-5: 把 BookVoice 实例化到 aitk
- P1-1: 代码脚手架(24 文件)
- P1-2: SKILL Prompt 模板(468 行)
- P1-3: Parser (Layer 1)
- P1-4: LLM 抽象层
- P1-5: Analyzer (Layer 2,本轮)
- P1-6: Style Router + Script Generator (Layer 3 + 4,本轮)
- P1-7 / P1-8: 接下来,TTS + CLI 端到端
