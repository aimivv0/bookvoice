# BookVoice · AI 书籍解读音频生成系统

> 不是"念书"是"拆书"—— 上传任意书籍,自动选解读风格,生成深度解读脚本,合成中文有声音频。

[English Documentation](./README_EN.md)

**BookVoice** 把一本书变成一段 15-60 分钟的**深度解读音频**(类似得到 APP / 樊登读书 / Blinkist 那种),而不是把书的原文用 TTS 念一遍。系统自动识别书的类型(小说 / 商业 / 工具书 / 哲学 / 历史 / 科普),自动选择对应的解读风格(Storyteller / Analyst / Teacher / Philosopher / Narrator),生成结构化脚本,最后用 CosyVoice / Edge-TTS 等 provider 合成中文音频。

---

## 项目状态

- ✅ **当前阶段**: Phase 1 MVP 已完成;Phase 2 已交付 `P2-TTS-1`(TTS 多 provider) 与 `P2-UI-1`(Gradio Web Dashboard)代码
- 📦 **基于框架**: [aitk](../aitk/) v1
- 🎯 **当前可用**: `python cli.py -i 书.txt -o 输出.mp3 --tts-provider edge` 或 `python web.py`
- ⏸️ **当前阻塞**: `cosyvoice` 真实试听还需用户补 `SILICONFLOW_API_KEY`

详细状态见 `memory-bank/activeContext.md` 和 `memory-bank/progress.md`。

## 核心架构(五层 Pipeline)

```
PDF/EPUB/TXT → [Parser] → [Analyzer] → [Style Router] → [Script Generator] → [TTS Engine] → MP3 + SRT
                  ↓            ↓              ↓                   ↓                ↓
              MinerU      DeepSeek/      五种 SKILL        DeepSeek 生成      CosyVoice /
                          GLM/Claude     自动路由              脚本           Edge-TTS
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

```bash
# 1. 安装依赖(示例:清华镜像)
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 2. 参考 .env.example 创建 .env,填入 LLM key
#    若要体验 CosyVoice,再补 SILICONFLOW_API_KEY

# 3. 命令行生成音频
python cli.py -i tests/fixtures/demo_book.txt -o output/demo.mp3 --tts-provider edge

# 4. 只生成脚本(JSON)
python cli.py -i tests/fixtures/demo_book.txt -o output/demo.json --no-tts
```

## Web UI

除命令行外,BookVoice 提供 Gradio Web Dashboard:

```bash
python web.py
python web.py --port 7861
python web.py --no-browser
```

启动后默认打开 `http://127.0.0.1:7860`。

浏览器内可以:

- 上传 `.pdf` / `.txt` / `.md` / `.markdown` / `.docx`(<= 100 MB)
- 切换 `TTS provider / voice / LLM provider / skill`
- 调整 `duration`(15-60 分钟)
- 临时填写 LLM / TTS API key;留空时回退 `.env`
- 查看五层 Pipeline 进度,并直接试听或下载 MP3 / Script JSON

## 项目组织(基于 aitk 框架)

```
bookvoice/
├── AGENTS.md                 项目工作约定
├── CLAUDE.md                 极简引用层
├── README.md
├── cli.py                    CLI 入口
├── web.py                    Gradio Web UI 入口
├── core/                     五层 Pipeline 实现 + pipeline 抽象
├── skills/                   五种 SKILL 元数据
├── prompts/                  prompt 模板
├── tests/                    单元 / CLI / Web / 集成测试
├── specs/                    feature 规格
├── decisions/                架构决策记录
├── memory-bank/              项目持久状态(六文件)
├── docs/
│   └── legacy/               原始需求归档(参考用,非最新)
└── .claude/                  agent / cmd / 模板配置
```

## 关键约束(已 settle)

| 维度 | 选择 | 理由 |
|---|---|---|
| **LLM** | DeepSeek (主) + GLM-4-Flash (备) + Claude (高端) | 完全免费 / 接近免费,中文质量高 |
| **PDF 解析** | MinerU | 中文版式 + 扫描件支持,Apache-2.0 |
| **TTS** | CosyVoice + Edge-TTS | 默认 CosyVoice,无 key 自动 fallback Edge |
| **Web UI** | Gradio | Apache-2.0,AI 应用事实标准 |
| **License** | MIT(项目) + 全 Apache/MIT 依赖 | 可商业化,避开 AGPL |
| **语言** | 中文(代码标识符英文) | 用户约束 |

详见 `decisions/`。

## License

MIT
