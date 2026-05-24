# systemPatterns — BookVoice 架构与模式

> 本文件记录 BookVoice 的核心架构。**变更需有对应的 ADR**。

---

## 整体架构(五层 Pipeline)

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 1: Parser(文件解析)                                │
│  PDF / EPUB / TXT / DOCX / MD → 结构化文本 + 元数据         │
│  实现: MinerU(PDF)/ ebooklib(EPUB)/ python-docx(DOCX)│
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 2: Analyzer(书籍分析)                              │
│  - 类型识别: 小说/商业/工具书/哲学/历史                     │
│  - 核心论点提炼(3-5 个)                                    │
│  - 金句抽取(5-10 条)                                       │
│  - 结构分析(章节/人物/时间线)                              │
│  长书走 MapReduce(分章节 → 摘要 → 聚合)                   │
│  实现: core/analyzer.py 调用 core/llm.py                    │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 3: Style Router(风格路由)                          │
│  根据 Analyzer 输出的 book_type 选择 SKILL                  │
│  实现: core/style_router.py(简单字典 + 阈值规则)          │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 4: Script Generator(脚本生成)                      │
│  加载对应 SKILL 的 prompt → LLM 生成结构化脚本              │
│  输出含情感标注 / 停顿标注                                  │
│  实现: core/script_gen.py + skills/<skill>.py + prompts/    │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 5: TTS Engine(音频合成)                            │
│  多 provider 抽象层(P2,ADR 0007):                        │
│    - cosyvoice(默认):SiliconFlow CosyVoice 2-0.5B + openai SDK│
│    - edge(永久 fallback):Edge-TTS(zh-CN-YunyangNeural)  │
│  顶层 synthesize() 解析 provider + 解析 voice + 拼接 MP3    │
│  Provider 实现:core/tts_providers/{edge,cosyvoice}.py     │
│  实现: core/tts_engine.py + core/tts_providers/             │
└─────────────────────────────────────────────────────────────┘
```

## 关键不变量(不允许破坏)

1. **五层顺序不变**: Parser → Analyzer → Router → Generator → TTS
2. **不允许跨层调用**: Parser 不能直接调 TTS
3. **每层标准化 I/O**: 用 dataclass 或 TypedDict 定义,**不要传 dict**
4. **LLM 调用统一走 `core/llm.py`**: 业务代码不直接 import openai/anthropic SDK
5. **TTS 调用统一走 `core/tts_engine.synthesize()`**(P2,ADR 0007): 业务代码不直接 import edge_tts / openai(给 TTS 用),provider 扩展只改 `core/tts_providers/`

## 五种 SKILL 设计

| SKILL | 适用 book_type | 解读结构 |
|---|---|---|
| **Storyteller** | fiction | 钩子 → 背景 → 情节 → 人物 → 主题 → 金句 → 收获 |
| **Analyst** | business / science | 问题 → 论点 → 框架 → 案例 → 对比 → 行动建议 → 总结 |
| **Teacher** | practical / tech | 学习目标 → 概念 → 步骤 → 误区 → 例子 → 进阶 → 路径 |
| **Philosopher** | philosophy | 问题 → 背景 → 观点 → 对比 → 反思 → 应用 → 开放 |
| **Narrator** | history / biography | 时代 → 人物 → 转折 → 背景 → 评价 → 启示 → 遗产 |

科普书走 Analyst(突出论点框架)或 Teacher(突出循序渐进),无独立 Science SKILL。

## 数据流(JSON Schema)

### Parser → Analyzer
```json
{
  "metadata": {"title": "...", "author": "...", "word_count": 85000},
  "chapters": [
    {"index": 1, "title": "...", "content": "...", "word_count": 5000}
  ]
}
```

### Analyzer → Router → Generator
```json
{
  "book_type": "business",
  "confidence": 0.95,
  "core_themes": ["领导力", "..."],
  "key_chapters": [1, 3, 5],
  "key_insights": ["..."],
  "quotes": ["..."],
  "structure": {"chapters": 12, "total_words": 85000}
}
```

### Generator → TTS
```json
{
  "skill_used": "analyst",
  "duration_target": 30,
  "sections": [
    {
      "id": 1,
      "title": "开场",
      "text": "...",
      "emotion": "neutral",
      "pause_before": 0,
      "pause_after": 800,
      "duration_estimate_sec": 120
    }
  ],
  "total_words": 8500,
  "estimated_duration_sec": 1700
}
```

## 长文处理:MapReduce 策略

```
原书(85000 字)
   ↓ 分块(每块 ~ 8000 字,按章节边界切)
[chunk 1] [chunk 2] ... [chunk N]
   ↓ 并行 LLM(每块独立提炼)
[summary 1] [summary 2] ... [summary N]
   ↓ Reduce(全局聚合 + 去重)
最终 analysis JSON
```

阈值: 书 > 50k 字时启用 MapReduce,以下走单次调用。

## 错误处理与恢复

- **断点续传**: 每层完成后落盘中间结果(`output/.cache/<book-hash>/<layer>.json`),失败时下次从缓存恢复
- **LLM 超时重试**: 3 次指数退避(1s / 4s / 16s)
- **TTS 失败**: 单段失败不影响整体,标记缺失,音频里插入静音 + 警告日志
- **缓存清理**: 用户可 `--no-cache` 强制重跑

## 配置层

```
config.yaml          项目默认配置(LLM provider / 默认 voice / 默认时长 ...)
.env                 API key 等敏感信息(gitignored)
CLI 参数             运行时覆盖
```

优先级: CLI > .env > config.yaml > 代码默认值
