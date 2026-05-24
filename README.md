# BookVoice · AI 书籍解读音频生成系统

> 不是"念书"是"拆书"—— 上传任意书籍,自动选解读风格,生成深度解读脚本,合成中文有声音频。

**BookVoice** 把一本书变成一段 15-60 分钟的**深度解读音频**(类似得到 APP / 樊登读书 / Blinkist 那种),而不是把书的原文用 TTS 念一遍。系统自动识别书的类型(小说 / 商业 / 工具书 / 哲学 / 历史 / 科普),自动选择对应的解读风格(Storyteller / Analyst / Teacher / Philosopher / Narrator),生成结构化脚本,最后用 Edge-TTS 合成中文音频。

---

## 项目状态

- 🔄 **当前阶段**: Phase 1 MVP 开发(P0-5 完成,准备 P1-1)
- 📦 **基于框架**: [aitk](../aitk/) v1
- 🎯 **MVP 目标**: 一本书 → 一段 15 分钟中文解读音频

详细状态见 `memory-bank/activeContext.md` 和 `memory-bank/progress.md`。

## 核心架构(五层 Pipeline)

```
PDF/EPUB/TXT → [Parser] → [Analyzer] → [Style Router] → [Script Generator] → [TTS Engine] → MP3 + SRT
                  ↓            ↓              ↓                   ↓                ↓
              MinerU      DeepSeek/      五种 SKILL        DeepSeek 生成      Edge-TTS
                          GLM/Claude     自动路由              脚本           (YunyangNeural)
```

## 五种解读 SKILL

| SKILL | 适用 | 解读逻辑 | 语音风格 |
|---|---|---|---|
| **Storyteller** | 小说 / 文学 | 情节 → 人物 → 主题 → 金句 | 情感丰富 |
| **Analyst** | 商业 / 管理 / 科普 | 论点 → 框架 → 案例 → 建议 | 清晰有力 |
| **Teacher** | 工具书 / 技术 / 自我提升 | 概念 → 步骤 → 例子 → 强调 | 循序渐进 |
| **Philosopher** | 哲学 / 思想 / 心理 | 本质 → 对比 → 思考 → 映射 | 沉稳深邃 |
| **Narrator** | 历史 / 传记 / 纪实 | 背景 → 人物 → 转折 → 意义 | 娓娓道来 |

## 快速开始

(MVP 还在开发,这是预期使用方式)

```bash
# 配置 API Key(选一个,DeepSeek 几乎免费)
cp .claude/settings.local.json.example .claude/settings.local.json
# 编辑填入 DeepSeek 或 GLM-4 key

# 安装依赖
pip install -r requirements.txt

# 跑一本书
python cli.py --input "我的书.pdf" --output "解读.mp3" --duration 30
```

## 项目组织(基于 aitk 框架)

```
pingshu/
├── AGENTS.md                 跨工具约定(项目级)
├── CLAUDE.md                 极简引用层
├── memory-bank/              项目持久状态(六文件)
├── decisions/                架构决策记录
├── specs/                    feature 规格
├── docs/
│   └── legacy/               原 4 份 md 归档(参考用,非最新)
├── .claude/                  Claude Code 配置(5 agent + 4 skill + 2 cmd)
└── (代码目录,Phase 1 即将创建)
    ├── core/                 五层 Pipeline 实现
    ├── skills/               五种 SKILL prompt + 路由
    ├── prompts/              prompt 模板
    └── tests/                测试
```

## 关键约束(已 settle)

| 维度 | 选择 | 理由 |
|---|---|---|
| **LLM** | DeepSeek (主) + GLM-4-Flash (备) + Claude (高端) | 完全免费 / 接近免费,中文质量高 |
| **PDF 解析** | MinerU | 中文版式 + 扫描件支持,Apache-2.0 |
| **TTS** | Edge-TTS (`zh-CN-YunyangNeural`) | 免费,中文新闻播报感 |
| **Web UI** | Gradio | Apache-2.0,AI 应用事实标准 |
| **License** | MIT(项目) + 全 Apache/MIT 依赖 | 可商业化,避开 AGPL |
| **语言** | 中文(代码标识符英文) | 用户约束 |

详见 `decisions/`。

## License

MIT
