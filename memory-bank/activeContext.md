# activeContext — 当前焦点

> **这是最重要的文件。** 切换对话 / 重启会话后,agent 必须读完本文件才知道"上次停在哪、现在该做什么"。

**最后更新**: 2026-05-24
**当前阶段**: **P2-TTS-1 代码闭环 🎉** — tts-multi-provider 五层都跑通,等用户真实试听后才算 100% Done

---

## 现在在做什么

🟡 **进行中:`web-dashboard` feature Phase 1 MVP**(Gradio Web UI)。**PRD 已完成,等待 architect 设计**。

- `specs/web-dashboard/requirements.md` Status=Draft,22 条 EARS / 3 个用户故事 / 11 条边界 / 7 个开放问题
- **Phase 拆分**:Phase 1(本 feature,2-3 天)只覆盖单次工作流;Phase 2(偏好持久化 + API key 安全存储)与 Phase 3(历史 / 仪表盘 / 队列)作为后续独立 feature
- 用户已拍板:Gradio + 全能 Dashboard(分 phase)+ 不取代 CLI(共享 core/)+ 重点是 provider 切换体验
- 下一步:`architect` 出 `design.md` 解决 7 个开放问题(progress 集成 / 是否抽 `core/pipeline.py` / API key 注入方式 / TTS voice 候选列表 / 等)

---

✅ **tts-multi-provider feature 代码部分全部完成**(T1-T9,10 个 commit)。`python cli.py -i book.txt -o out.mp3 --tts-provider cosyvoice` 已可跑(需要 SILICONFLOW_API_KEY)。
⏸️ **T10 真实试听等待中** — 用户尝试注册 SiliconFlow 遇到邮箱问题(.xyz / Gmail 不行),建议改手机号 / QQ / 163 邮箱或微信扫码登录。**用户拿到 key 后回来再跑** `python cli.py -i tests/fixtures/demo_book.txt -o output/cosyvoice_smoke.mp3 --tts-provider cosyvoice --duration 15` 听一耳朵。

### tts-multi-provider 实施清单(T1-T9 done,T10 pending,T11-T12 收尾中)

| Task | 状态 | Commit | 内容 |
|---|---|---|---|
| T1 | ✅ | `506ae06` | `core/tts_providers/` 子包骨架 |
| T2 | ✅ | `5693e87` | PROVIDERS 表 + TTSProviderConfig |
| T3 | ✅ | `0dbc7b2` | TTSProvider Protocol + 异常 |
| T4 | ✅ | `733205c` | EdgeProvider(P1 逻辑迁) |
| T5 | ✅ | `f09e517` | CosyVoiceProvider(openai SDK) |
| T6a | ✅ | `99ee9c4` | 重构 tts_engine.py(280 行,顶层抽象+retry+fallback) |
| T6b | ✅ | (验证) | P1 兼容 import + cli --help OK |
| T7 | ✅ | `5361551` | cli.py `--tts-provider` + `--voice` 默认 None |
| T8 | ✅ | `790b1df` | .env.example + config.yaml |
| T9 | ✅ | `96caf41` | tests/integration/ + live marker |
| **T10** | ⏸️ | (无代码) | **等用户拿 SiliconFlow key 真实试听** |
| T11 | 🟡 | 进行中 | 本文件 + progress.md 更新 |
| T12 | ⏳ | 待做 | spec 三文件 Status 标 Done |

### tts-multi-provider 关键决策(已在 design.md / ADR 0007)
- **架构**:与 `core/llm.py` 同构 — `PROVIDERS` 表 + 数据类 + Provider 类(Protocol)
- **默认 provider**: `cosyvoice`(SiliconFlow CosyVoice 2-0.5B,MOS 5.53),无 key 静默 fallback `edge`
- **CosyVoice voice 默认**: `FunAudioLLM/CosyVoice2-0.5B:alex`(沉稳男声,8 个预置音色都支持中文合成)
- **字符上限**: 128,000 字符,**无需二次分块**
- **response_format**: mp3(与 P1 链路零改造)
- **Retry**: tenacity 顶层 3 次(1s→4s→16s),与 LLM 同构
- **CosyVoice 复用 openai SDK** + `httpx.Client(trust_env=False)` 跳 Windows 代理(P1 已踩过坑)

### 测试基线
- 198 个 unit/CLI 测试全过 + 1 个 live 集成测试(deselected,需 `pytest -m live` + SILICONFLOW_API_KEY 触发)
- 全套 `pytest` < 30 秒(含 tenacity retry 等待 17 秒的那个 test)

---

## 下一步(等用户回来决定)

### 优先级最高:**T10 真实试听**(阻塞 feature 闭环)

用户拿到 SiliconFlow key 后:
1. `.env` 加 `SILICONFLOW_API_KEY=sk-xxx`
2. 跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/cosyvoice_smoke.mp3 --tts-provider cosyvoice --duration 15`
3. 跑 `python cli.py -i tests/fixtures/demo_book.txt -o output/edge_smoke.mp3 --tts-provider edge --duration 15` 对比
4. 听一耳朵,主观对比是不是真比 Edge-TTS 自然
5. 不满意 → 试 voice `:charles` / `:claire` / `:david` 等;还不满意 → 考虑接 SiliconFlow 的 Fish-Speech 或后续 P3 接豆包

### Phase 2 候选(按用户最新反馈排)

1. **TTS 配置 UI 控制台**(用户 2026-05-24 反馈):**新需求**。让用户在 UI 上选 TTS provider / voice,支持免费 + 收费混合配置。形态待定(Gradio Web UI / CLI 子命令 / `.toml` 偏好文件),需要 PM + architect 走 spec 流程。这个 feature 部分会吸收原"Gradio Web UI"候选,但聚焦点是"配置中心"而非全功能 UI
2. **Prompt 字数控制强化**:短脚本 +100%,长脚本 +10%(可接受)。改 prompt 硬约束 + max_tokens 收紧
3. **真实 PDF 端到端验证**:MinerU 未真跑过,装 mineru + 跑一本真实 PDF
4. **EPUB 解析**:自实现 EPUB → text,避开 ebooklib AGPL
5. **长书 MapReduce 完整实现**(当前 Analyzer 抽样截断)
6. **TTS 升级 P2**:接豆包 Seed-TTS 2.0 或 Qwen3-TTS(本 feature 抽象层已经把扩展点开好)
7. **emotion → CosyVoice 情感参数映射**(CosyVoice 2 据说支持 `<|endofprompt|>` 控制情感,本 feature 显式不做,留 P3)

---

## 活跃的关键决策(已 settle)

- **基于 aitk 框架**: 沿用 aitk 全部 SOP
- **五层 Pipeline**: Parser → Analyzer → Style Router → Script Generator → TTS
- **5 种 SKILL**: prompt + 元数据常量已实现,**全部解读逻辑在 prompt 里**(AGENTS.md 5.2)
- **LLM**: Anthropic 兼容层(三家内置)+ OpenAI 兼容(custom provider,中转站,ADR 0006)
- **TTS**: 多 provider 抽象(ADR 0007)— 默认 cosyvoice,fallback edge
- **Parser**: TXT/DOCX/MD/PDF(mineru)已实现
- **Analyzer**: 短书单次 / 长书抽样,MapReduce 留 P2
- **Style Router**: 字典 + threshold,不调 LLM
- **Script Generator**: 按 skill 加载 prompt + 占位符填充 + JSON 解析 + 时长估算
- **License**: MIT
- **EPUB**: 推迟到 Phase 2
- **代码布局**: 顶层 flat + `core/tts_providers/` 子包(ADR 0007 加)
- **Python**: 3.12 + 清华镜像
- **章节切分约定**:H1 是书名 / H2(MD)+ Heading 1(DOCX)+ "第X章" 关键字(TXT)= 章节边界
- **中文语速**:280 字/分钟(estimate duration 用)

## 用户已明确的约束

1. ✅ 完全免费 + 保证质量(Edge-TTS 永久 fallback 路径保留)
2. ✅ 上传 GitHub(项目名 `bookvoice`)
3. ✅ License 干净(MIT)
4. ✅ 内存友好(< 4GB 峰值目标)— CosyVoice 走云 API 不破坏这点
5. ✅ 后续可能商业化
6. ✅ 中文优先

## 阻塞项

- ⏸️ **T10 真实试听等用户**:SiliconFlow 注册遇阻(邮箱问题),用户已被建议改手机号/QQ/163 注册。不阻塞 T11/T12 的代码闭环

## 已知质量问题(待 P2 处理)

- **Script 字数控制弱**:目标 3 分钟(840 字)的脚本实际生成 1673 字 ≈ 6 分钟。prompt 写"严格控制 ±15%"但 deepseek-v3.2 不遵守。可能修复:收紧 max_tokens / 重写 prompt 硬约束 / 后处理 LLM 调用要求压缩
- **标点格式不严格**:LLM 偶尔混用西文 / 半角标点,影响 TTS 念稿停顿自然度
- **config.yaml 的 tts.provider 字段未被代码读**(P1 遗留):cli.py 走 CLI 选项 / env / 代码 DEFAULT_PROVIDER,绕过 yaml。T8 已在 yaml 加注释说明。后续如要让 yaml 真正生效,需要 cli.py 加载 yaml + 注入到 synthesize(可能在 UI 控制台 feature 里一起做)

## 重要的最近变更

- **2026-05-24**: **tts-multi-provider feature 代码闭环 🎉**。T1-T9 完成,10 个 commit。`core/tts_providers/` 子包(4 文件)+ 重写 `core/tts_engine.py`(110 → 280 行,顶层抽象 + retry + fallback)+ `cli.py` 加 `--tts-provider` flag + `.env.example` + `config.yaml` + 集成测试占位。**测试 150 → 198**(+48,新增 5 个 test 文件 + CLI 3 测试)。T10 真实试听等待用户拿 SiliconFlow key
- **2026-05-24**: 用户提出新方向 **TTS 配置 UI 控制台**:让用户在 UI 自选 provider / voice,支持免费 + 收费混合。已记 Phase 2 候选,等当前 feature Done 后走 start-feature SOP
- **2026-05-24**: **P1-8 CLI 完成,P1 MVP 全部收官 🎉**。`cli.py` 串联五层 + click + rich + dotenv 自动加载 + 友好错误处理
- **2026-05-24**: **P1-7 TTS 完成,五层 Pipeline 真实端到端跑通**。Edge-TTS + pydub,P2 升级到 CosyVoice
- **2026-05-24**: **真实 LLM 链路首次跑通**(deepseek-v3.2 via openclawroot.com 中转站)
- **2026-05-24**: **Windows 系统代理坑修复**。`httpx.Client(trust_env=False)`(LLM 与 CosyVoice 都用)
- **2026-05-24**: 加入 custom LLM provider OpenAI 兼容中转站(ADR 0006)
- **2026-05-23**: P1-1 ~ P1-6 完成

## 历史背景(给新对话 agent 看的)

- P0-1 ~ P0-4: 在 `B:\CODE\CC\aitk\` 构建了 aitk 框架 v1
- P0-5: 把 BookVoice 实例化到 aitk
- P1-1 ~ P1-8: 五层 Pipeline + CLI 端到端
- **P2-TTS-1**: tts-multi-provider feature(本轮,代码闭环 + 待真实试听)
- **P2 候选(下一个 feature)**: TTS 配置 UI 控制台 / Prompt 字数控制 / 真实 PDF / EPUB / 长书 MapReduce
