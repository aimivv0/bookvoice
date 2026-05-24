# activeContext — 当前焦点

> **这是最重要的文件。** 切换对话 / 重启会话后,agent 必须读完本文件才知道"上次停在哪、现在该做什么"。

**最后更新**: 2026-05-24
**当前阶段**: **P2 启动** — tts-multi-provider feature design 完成,等 developer 实现

---

## 现在在做什么

✅ **P1 MVP 已收官**(150/150 测试通过,五层 Pipeline 端到端跑通)。
🏗️ **P2 第一个 feature 进入 design 阶段**: `specs/tts-multi-provider/`
- ✅ requirements.md(19 条 EARS,Approved)
- ✅ design.md(本次产出,Draft,~400 行,等 review)
- ✅ ADR 0007 TTS 多 provider 抽象层(Accepted)
- ⏳ tasks.md(下一步,由 PM 拆 task)
- ⏳ 实现(等 developer)

### tts-multi-provider 关键决策(已在 design.md / ADR 0007)
- **架构**:与 `core/llm.py` 同构 — `PROVIDERS` 表 + 数据类 + Provider 类(Protocol)
- **默认 provider**: `cosyvoice`(SiliconFlow CosyVoice 2-0.5B,MOS 5.53),无 key 静默 fallback `edge`
- **CosyVoice voice 默认**: `FunAudioLLM/CosyVoice2-0.5B:alex`(沉稳男声,8 个预置音色都支持中文合成)
- **字符上限**: SiliconFlow 端点 1-128,000 字符,**无需二次分块**(ScriptSection 100-300 字远低于上限)
- **response_format**: mp3(与 P1 链路零改造)
- **Retry**: tenacity 在顶层 synthesize 循环,每段 3 次(1s→4s→16s),与 LLM 同构
- **新文件**: `core/tts_providers/{__init__,base,edge,cosyvoice}.py`,SDK 复用 `openai>=1.50`(0 新依赖)

---

### P1 完成清单(历史)

✅ **P1 MVP 已全部完成 🎉**。五层 Pipeline 全部实现,CLI 端到端真实跑通。

### P1 八个任务完成清单
- ✅ P1-1 脚手架(24 文件)
- ✅ P1-2 五种 SKILL prompt 模板(468 行)
- ✅ P1-3 Parser(TXT/DOCX/MD 真跑通,PDF 走 mineru CLI mock 验证)
- ✅ P1-4 LLM 抽象层(支持 anthropic + openai 双协议)
- ✅ P1-5 Analyzer(短书单次,长书抽样截断)
- ✅ P1-6 Style Router + Script Generator
- ✅ P1-7 TTS Engine(Edge-TTS + pydub,真合成出 MP3)
- ✅ P1-8 CLI 端到端(click + rich + dotenv + 友好错误)

### 加分项(非 P1 列表内但已做)
- ✅ Custom Provider 支持 OpenAI 兼容中转站(ADR 0006)
- ✅ Windows 系统代理坑修复(`httpx.Client(trust_env=False)`)
- ✅ `scripts/dryrun.py` 端到端验证工具(mini 假书 → 全链路)

### 当前能力
```bash
# 任意 TXT/MD/DOCX,出 MP3
python cli.py -i 你的书.txt -o out.mp3 --duration 30
# 只产脚本,不合成
python cli.py -i 你的书.txt -o script.json --no-tts
# 显式 SKILL 或换 voice
python cli.py -i 你的书.txt -o out.mp3 --skill philosopher --voice zh-CN-XiaoxiaoNeural
```

### 真实验证(已跑过)
- **dryrun + TTS**:deepseek-v3.2 via 中转站 + Edge-TTS YunyangNeural → 4.3 分钟 MP3(85.8s 总耗时)
- **CLI 真实端到端**(--no-tts):demo_book.txt 352 字 → 4625 字脚本(目标 4200,+10% 误差),128.2s

## 下一步(等用户回来决定)

**P1 收官,等用户反馈决定 Phase 2 方向**。候选(按用户实际反馈排序):

1. **TTS 升级**(用户已反馈"声音不自然") — 接入字节豆包 Seed-TTS 2.0 / 阿里 Qwen3-TTS,**需要用户额外注册一个 TTS 服务的 key**(豆包用火山引擎控制台,Qwen3-TTS 用阿里百炼控制台);代码侧:加 TTS 抽象层 + provider 实现 + tests + ADR。预计 2-3 小时
2. **Prompt 字数控制强化** — 短脚本(2-3 分钟)生成时超标 100%,长脚本(15 分钟)+10% 可接受。改 prompt 硬约束 + max_tokens 收紧
3. **真实 PDF 端到端验证** — MinerU 还没真跑过(用户没装),装 mineru + 跑一本真实小 PDF
4. **EPUB 支持** — 自实现 EPUB → text(避开 ebooklib AGPL),P2 候选
5. **Gradio Web UI** — 非命令行用户友好
6. **长书 MapReduce 完整实现**(当前 Analyzer 是简化抽样版)

**当下最推荐**:让用户拿一本他真感兴趣的真实书跑一次,听一耳朵,**最大痛点决定下一站**(很可能是 TTS 升级)。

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
