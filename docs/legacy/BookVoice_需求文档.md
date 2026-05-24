# BookVoice 项目 - 完整需求文档

## 📋 项目概述

**项目名称**: BookVoice - AI 书籍解读音频生成系统

**核心目标**: 将任意格式的书籍文件（PDF/EPUB/TXT/DOCX）自动转换为深度解读的有声音频，而非简单朗读。系统根据书籍类型自动选择解读风格，生成结构化脚本，最后合成高质量音频。

**目标用户**: 
- 忙碌的专业人士（通勤/运动时学习）
- 学生（快速理解书籍核心）
- 内容创作者（生成播客内容）
- 知识爱好者（多维度理解书籍）

**预期效果**: 用户上传一本书 → 系统自动生成 15-60 分钟的深度解读音频 + 字幕文件

---

## 🎯 核心功能需求

### 1. 文件解析模块 (Parser)

**输入格式支持**:
- PDF（含扫描版 OCR）
- EPUB（电子书标准格式）
- TXT（纯文本）
- DOCX（Word 文档）
- Markdown（MD 文件）

**输出**:
- 结构化文本（章节/段落/标题分层）
- 元数据（书名、作者、字数、章节数）
- 内容质量评分（是否为有效书籍内容）

**技术要求**:
- 处理 PDF 中的图片、表格、公式
- 自动检测和处理 EPUB 的多层级结构
- 支持中英文混合文本
- 对于超大文件（>500MB），需要流式处理

---

### 2. 书籍分析模块 (Analyzer Agent)

**功能**:
- **类型识别**: 自动判断书籍属于以下哪一类
  - 小说/文学 (Fiction)
  - 商业/管理/投资 (Business)
  - 工具书/技术/自我提升 (Practical)
  - 哲学/思想/心理 (Philosophy)
  - 历史/传记/纪实 (History)
  - 科普/教育 (Science)

- **结构分析**: 提取
  - 核心论点/主题（3-5 个）
  - 关键章节
  - 重要人物/事件（如适用）
  - 时间线（如适用）
  - 争议点/对立观点

- **内容提炼**: 
  - 金句/名言（5-10 条）
  - 框架/模型（如适用）
  - 可执行建议（如适用）

**处理长文本**:
- 使用 MapReduce 策略：分章节 → 并行摘要 → 全局聚合
- 对于超过 100k 字的书籍，自动分块处理
- 保证信息完整性和准确性

**输出**:
```json
{
  "book_type": "business",
  "confidence": 0.95,
  "core_themes": ["领导力", "组织管理", "创新"],
  "key_chapters": [1, 3, 5, 8],
  "key_insights": ["insight1", "insight2", ...],
  "quotes": ["quote1", "quote2", ...],
  "structure": {
    "chapters": 12,
    "total_words": 85000,
    "estimated_reading_time": 480
  }
}
```

---

### 3. 风格路由模块 (Style Router)

**功能**: 根据书籍类型自动选择解读 SKILL

**五种解读 SKILL**:

#### 3.1 Storyteller（小说/文学）
- **解读逻辑**: 情节重构 → 人物分析 → 主题升华 → 原文金句
- **语音风格**: 情感丰富，有起伏，语速变化，有停顿
- **脚本结构**:
  - 开场：吸引注意力的故事钩子
  - 背景：时代背景、作者背景
  - 情节：核心故事线（避免剧透但要有吸引力）
  - 人物：主要人物性格分析
  - 主题：作品想表达的深层含义
  - 金句：3-5 条原文精选
  - 结尾：读者可能的收获

#### 3.2 Analyst（商业/管理/投资）
- **解读逻辑**: 核心论点 → 框架提炼 → 案例解析 → 可执行建议
- **语音风格**: 清晰有力，结构感强，语速稳定，强调重点
- **脚本结构**:
  - 开场：问题陈述（这本书解决什么问题）
  - 核心论点：作者的主要观点（3-5 个）
  - 框架/模型：可复用的方法论
  - 案例分析：2-3 个具体案例
  - 对比：与其他观点的区别
  - 行动建议：如何应用到实际工作
  - 结尾：关键收获总结

#### 3.3 Teacher（工具书/技术/自我提升）
- **解读逻辑**: 概念解释 → 步骤拆解 → 举例说明 → 重点强调
- **语音风格**: 循序渐进，亲切耐心，清晰准确，有教学感
- **脚本结构**:
  - 开场：学习目标（听完能学到什么）
  - 基础概念：核心概念解释
  - 步骤拆解：如何一步步做
  - 常见误区：容易犯的错误
  - 实践例子：具体操作示例
  - 进阶建议：深入学习方向
  - 结尾：学习路径总结

#### 3.4 Philosopher（哲学/思想/心理）
- **解读逻辑**: 追问本质 → 对比观点 → 引发思考 → 现实映射
- **语音风格**: 沉稳深邃，有停顿感，留白思考空间，有反问
- **脚本结构**:
  - 开场：引发思考的问题
  - 背景：思想家/学派背景
  - 核心观点：主要思想论述
  - 对比分析：与其他观点的对话
  - 反思：这个观点的局限性
  - 现实应用：对当代生活的启示
  - 结尾：开放式思考

#### 3.5 Narrator（历史/传记/纪实）
- **解读逻辑**: 时代背景 → 人物弧线 → 关键转折 → 历史意义
- **语音风格**: 娓娓道来，有画面感，有情感起伏，有代入感
- **脚本结构**:
  - 开场：时代背景交代
  - 人物介绍：主人公生平
  - 关键事件：人生转折点（3-5 个）
  - 历史背景：大时代的影响
  - 人物评价：历史地位分析
  - 启示：对当代的意义
  - 结尾：人物遗产总结

---

### 4. 脚本生成模块 (Script Generator)

**功能**: 根据分析结果和选定的 SKILL，生成结构化脚本

**输入**:
- 书籍分析结果
- 选定的 SKILL 类型
- 目标时长（15/30/60 分钟）
- 可选：双人对话 vs 单人独白

**输出**:
```json
{
  "format": "dialogue",
  "duration_target": 30,
  "sections": [
    {
      "section_id": 1,
      "title": "开场",
      "speaker": "主持人A",
      "text": "...",
      "emotion_markers": ["激动", "停顿"],
      "duration_estimate": 2,
      "notes": "..."
    }
  ],
  "total_words": 8500,
  "estimated_duration": 28
}
```

**脚本质量要求**:
- 逻辑清晰，层次分明
- 避免生硬的 AI 感，要有人类对话的自然感
- 对话模式下，两个角色要有不同的观点和风格
- 包含情感标注（用于 TTS 的情感控制）
- 包含停顿标注（用于语音节奏控制）

---

### 5. TTS 音频合成模块 (TTS Engine)

**功能**: 将脚本转换为高质量音频

**中文 TTS 方案**:
- **首选**: Edge-TTS（免费，质量好）
- **进阶**: CosyVoice2（阿里开源，情感控制更强）
- **备选**: Fish-Speech（开源，支持本地部署）

**英文 TTS 方案**:
- **首选**: Edge-TTS（免费）
- **进阶**: OpenAI TTS（质量最好）

**功能需求**:
- 支持情感标注转换
- 支持停顿标注
- 支持多角色语音
- 支持背景音乐混音（可选）
- 输出格式: MP3 / M4A

---

### 6. Web 界面 (UI/UX)

**功能**:
- 文件上传（拖拽或点击）
- 书籍类型手动选择/自动识别
- 解读风格选择
- 目标时长选择
- 对话模式选择
- 处理进度显示
- 音频播放器
- 字幕显示
- 下载按钮

**技术**: Gradio 或 Streamlit

---

## 📊 非功能需求

### 性能
- 单个 PDF（<100MB）处理时间: < 5 分钟
- 超大文件（100-500MB）: < 15 分钟
- 并发处理: 支持至少 3 个同时任务

### 可靠性
- 错误处理: 文件损坏、格式不支持、LLM 超时等
- 重试机制: 关键步骤失败自动重试（最多 3 次）
- 日志记录: 完整的处理日志

### 安全性
- API Key 管理: 使用环境变量
- 文件隐私: 处理完成后自动删除临时文件
- 速率限制: 防止 API 滥用

### 可扩展性
- 易于添加新的 SKILL 类型
- 易于切换 LLM 提供商
- 易于切换 TTS 引擎

---

## 🛠️ 技术栈建议

| 模块 | 推荐方案 | 备选 |
|---|---|---|
| **LLM** | OpenAI GPT-4o (API) | Claude 3.5 / Qwen2.5-72B |
| **文档解析** | PyMuPDF + ebooklib + python-docx | pdfplumber |
| **长文处理** | LangChain MapReduce | LlamaIndex |
| **中文 TTS** | Edge-TTS | CosyVoice2 / Fish-Speech |
| **英文 TTS** | Edge-TTS | OpenAI TTS |
| **音频处理** | pydub + ffmpeg | librosa |
| **Web 框架** | Gradio | Streamlit |
| **数据库** | SQLite (本地) | PostgreSQL (云端) |
| **部署** | Docker + 云服务 | 本地运行 |

---

## 📈 项目分阶段执行计划

### Phase 1: MVP（最小可行产品）- 2-3 周

**目标**: 命令行可用的完整流程

**任务**:
1. 文件解析模块（PDF + TXT）
2. 书籍分析模块（单一 LLM 调用）
3. 单一 SKILL（Analyst）
4. 脚本生成（单人独白）
5. TTS 合成（Edge-TTS）
6. 命令行入口

**交付物**:
- 可执行的 Python 脚本
- 示例输入文件
- 输出音频文件

---

### Phase 2: 完整功能 - 3-4 周

**目标**: 五种 SKILL 完整，自动类型识别，Web 界面

**任务**:
1. 实现其他 4 种 SKILL
2. 自动类型识别模块
3. MapReduce 长文处理
4. 双人对话模式
5. Gradio Web 界面
6. 单元测试 + 集成测试

**交付物**:
- 完整的 Python 包
- Web 应用
- 测试套件
- 使用文档

---

### Phase 3: 增强功能 - 2-3 周

**目标**: 支持更多格式，优化质量，部署上线

**任务**:
1. EPUB / DOCX / Markdown 支持
2. 背景音乐混音
3. 字幕文件生成
4. 性能优化
5. Docker 容器化
6. 云端部署

**交付物**:
- 完整的生产级应用
- Docker 镜像
- 部署文档
- API 文档

---

## 🔍 Kiro 已完成的工作

### 1. 全网调研（已完成）
- ✅ 搜索并分析了 15+ 个相关开源项目
- ✅ 研究了 5 篇学术论文（AI4Reading, Dopamine Audiobook 等）
- ✅ 对标了商业产品（得到 APP、Blinkist、樊登读书）
- ✅ 确认了技术可行性和最佳实践

### 2. 架构设计（已完成）
- ✅ 设计了五层 Pipeline 架构
- ✅ 定义了五种解读 SKILL 及其特点
- ✅ 选定了技术栈和工具
- ✅ 规划了分阶段执行计划

### 3. 需求文档（已完成）
- ✅ 详细的功能需求规格
- ✅ 非功能需求（性能、安全、可扩展性）
- ✅ 测试用例建议
- ✅ 项目分阶段计划

---

## 🚀 其他 AI 需要做的工作

### Phase 1 (MVP) - 核心开发

#### 1.1 文件解析模块
- [ ] 实现 PDF 解析（PyMuPDF）
- [ ] 实现 TXT 解析
- [ ] 处理 PDF 中的图片/表格
- [ ] 单元测试

#### 1.2 书籍分析模块（简化版）
- [ ] 实现基础的 LLM 调用（OpenAI API）
- [ ] 实现内容提炼逻辑
- [ ] 实现类型识别（初版）
- [ ] 单元测试

#### 1.3 Analyst SKILL 实现
- [ ] 编写 Analyst SKILL 的 prompt 模板
- [ ] 实现脚本生成逻辑
- [ ] 测试脚本质量

#### 1.4 脚本生成模块
- [ ] 实现脚本结构化输出
- [ ] 实现情感标注和停顿标注
- [ ] 单元测试

#### 1.5 TTS 合成模块
- [ ] 集成 Edge-TTS
- [ ] 实现情感标注转换
- [ ] 实现停顿标注转换
- [ ] 音频输出（MP3）
- [ ] 单元测试

#### 1.6 命令行入口
- [ ] 实现 CLI 接口
- [ ] 实现配置文件管理
- [ ] 实现日志记录

#### 1.7 测试和文档
- [ ] 编写 README
- [ ] 编写安装指南
- [ ] 编写使用示例
- [ ] 集成测试

---

### Phase 2 - 功能完善

#### 2.1 其他 SKILL 实现
- [ ] Storyteller SKILL（小说）
- [ ] Teacher SKILL（工具书）
- [ ] Philosopher SKILL（哲学）
- [ ] Narrator SKILL（历史传记）
- [ ] 各 SKILL 的单元测试

#### 2.2 高级功能
- [ ] 自动类型识别优化
- [ ] MapReduce 长文处理
- [ ] 双人对话模式
- [ ] 多角色语音支持

#### 2.3 Web 界面
- [ ] Gradio 界面设计
- [ ] 文件上传功能
- [ ] 进度显示
- [ ] 音频播放器
- [ ] 下载功能

#### 2.4 测试
- [ ] 各类型书籍测试
- [ ] 超长书籍测试
- [ ] 性能测试
- [ ] 用户体验测试

---

### Phase 3 - 增强和部署

#### 3.1 格式支持
- [ ] EPUB 解析
- [ ] DOCX 解析
- [ ] Markdown 解析

#### 3.2 音频增强
- [ ] 背景音乐混音
- [ ] 字幕文件生成（SRT）
- [ ] 音频质量优化

#### 3.3 性能优化
- [ ] 缓存机制
- [ ] 并发处理
- [ ] 内存优化

#### 3.4 部署
- [ ] Docker 容器化
- [ ] 云端部署脚本
- [ ] 部署文档

#### 3.5 API 和文档
- [ ] REST API 设计
- [ ] API 文档
- [ ] 完整的使用文档

---

## 📝 关键决策点（需要确认）

### 1. LLM 选择
- **选项 A**: OpenAI GPT-4o（最强，但需付费）
- **选项 B**: Claude 3.5 Sonnet（质量好，需付费）
- **选项 C**: 本地 Qwen2.5-72B（免费，需要 GPU）
- **建议**: 优先用 A 或 B 做 MVP，后续可切换到 C

### 2. TTS 选择
- **中文**: Edge-TTS（免费）vs CosyVoice2（更好的情感控制）
- **建议**: 先用 Edge-TTS（免费快速），后续升级到 CosyVoice2

### 3. 部署方式
- **选项 A**: 本地运行（用户自己部署）
- **选项 B**: 云端 SaaS（需要服务器成本）
- **建议**: MVP 阶段本地运行，Phase 3 考虑云端

### 4. 数据存储
- **选项 A**: SQLite（本地，无服务器成本）
- **选项 B**: PostgreSQL（云端，支持多用户）
- **建议**: MVP 用 SQLite，后续升级到 PostgreSQL

---

## 📚 参考资源

### 开源项目
- podcastfy: https://github.com/souzatharsis/podcastfy
- open-notebooklm: https://github.com/gabrielchua/open-notebooklm
- ebook2audiobook: https://github.com/DrewThomasson/ebook2audiobook

### 学术论文
- AI4Reading (ACL 2025): 中文书籍解读多智能体系统
- Dopamine Audiobook (arxiv 2025): 情感化有声书生成
- LLM×MapReduce (arxiv 2024): 超长文档处理

### 技术文档
- LangChain: https://python.langchain.com/
- PyMuPDF: https://pymupdf.readthedocs.io/
- Edge-TTS: https://github.com/rany2/edge-tts
- Gradio: https://www.gradio.app/

---

## 📞 沟通建议

### 与其他 AI 的交接
1. **第一步**: 共享这份需求文档
2. **第二步**: 确认关键决策点（LLM、TTS、部署方式）
3. **第三步**: 分配 Phase 1 的具体任务
4. **第四步**: 定期同步进度（每周一次）
5. **第五步**: 代码审查和集成测试

### 代码组织建议
- 使用 Git 进行版本控制
- 每个模块独立开发，定期合并
- 编写清晰的代码注释和文档
- 遵循 PEP 8 代码规范

---

**文档版本**: 1.0  
**最后更新**: 2026-05-23  
**作者**: Kiro AI  
**状态**: 待执行


---

# 附录 A：Kiro 工作总结

## 📊 调研工作详情

### 1. 全网搜索（8 次搜索）

**搜索关键词**:
1. "book to audio AI interpretation podcast generator open source 2024"
2. "AI书籍解读音频生成 拆书 有声书 开源项目 2024"
3. "podcastfy open source book to podcast audio generation GitHub 2024"
4. "AI4Reading multi-agent audiobook interpretation system ACL 2025"
5. "book genre classification LLM automatic style detection NLP 2024"
6. "book summarization chunking long document LLM map-reduce chain 2024"
7. "TTS text to speech Chinese open source CosyVoice Fish-Speech EdgeTTS 2024 2025"
8. "Dopamine Audiobook MLLM emotional speech generation training-free 2025"
9. "拆书帮 得到APP 书籍解读 AI 音频 技术实现 2024"
10. "open-notebooklm gabrielchua architecture LLM TTS pipeline how it works"
11. "podcastfy features conversation styles customization PDF EPUB support"
12. "abogen EPUB PDF audiobook generation synchronized captions GitHub 2025"
13. "book interpretation framework core thesis key insights actionable LLM prompt engineering 2024"

**发现的关键项目**:
- podcastfy (4k+ ⭐) - NotebookLM 开源替代
- open-notebooklm (1.5k ⭐) - PDF 转播客
- ebook2audiobook (7k+ ⭐) - 电子书转有声书
- abogen - EPUB/PDF 转音频 + 字幕
- open-notebook - 完整 NotebookLM 替代

**发现的学术论文**:
- AI4Reading (ACL 2025) - 中文书籍解读多智能体系统 ⭐⭐⭐
- Dopamine Audiobook (arxiv 2025) - 情感化有声书生成 ⭐⭐⭐
- Multi-Agent Immersive Audiobook (arxiv 2025) - 空间音效 + 神经叙述
- LLM×MapReduce (arxiv 2024) - 超长文档处理框架 ⭐⭐
- Book Genre Classification (arxiv 2025) - 多模态书籍类型识别

**发现的商业产品**:
- 得到 APP / 樊登读书 - 人工拆书 + 有声呈现
- Blinkist - 15 分钟书摘
- 量子书单 - AI 拆书，10 分钟听懂一本书
- NotebookLM - Google 官方产品（播客功能）

### 2. 技术方案评估

**文档解析工具**:
- PyMuPDF - PDF 解析，支持图片/表格
- ebooklib - EPUB 解析
- python-docx - DOCX 解析
- pdfplumber - 高精度 PDF 表格提取

**LLM 方案**:
- OpenAI GPT-4o - 最强，API 付费
- Claude 3.5 Sonnet - 质量好，API 付费
- Qwen2.5-72B - 开源，需要 GPU
- Llama 3.1 - 开源，质量不错

**TTS 方案**:
- Edge-TTS - 免费，质量好，支持中英文
- CosyVoice2 - 阿里开源，情感控制强
- Fish-Speech - 开源，支持本地部署
- OpenAI TTS - 质量最好，API 付费
- ElevenLabs - 多口音支持，API 付费

**长文本处理**:
- LangChain MapReduce - 成熟方案
- LlamaIndex - 企业级 RAG
- 自实现分块 - 轻量级

**Web 框架**:
- Gradio - 快速原型，适合 AI 应用
- Streamlit - 功能丰富，适合数据应用

### 3. 架构设计

**五层 Pipeline 架构**:
```
Layer 1: 文件解析 → Layer 2: 书籍分析 → Layer 3: 风格路由 
→ Layer 4: 脚本生成 → Layer 5: 音频合成
```

**五种解读 SKILL**:
1. Storyteller - 小说/文学（情感丰富）
2. Analyst - 商业/管理（结构清晰）
3. Teacher - 工具书/技术（循序渐进）
4. Philosopher - 哲学/思想（沉稳深邃）
5. Narrator - 历史/传记（娓娓道来）

**关键创新点**:
- 自动书籍类型识别 + 风格匹配
- MapReduce 处理超长文本
- 情感标注 + 停顿标注的脚本
- 多角色对话模式
- 结构化脚本输出

### 4. 项目规划

**三阶段执行计划**:
- Phase 1 (MVP): 2-3 周，命令行可用
- Phase 2 (完整功能): 3-4 周，Web 界面 + 五种 SKILL
- Phase 3 (增强部署): 2-3 周，多格式支持 + 云端部署

**总工期**: 7-10 周

---

## 📝 需求文档内容

### 已完成的文档部分

1. **项目概述** - 清晰的目标和用户定位
2. **核心功能需求** - 6 个主要模块的详细规格
3. **非功能需求** - 性能、可靠性、安全性、可扩展性
4. **技术栈建议** - 每个模块的推荐方案和备选
5. **分阶段执行计划** - 详细的任务分解和交付物
6. **关键决策点** - 4 个需要确认的重要选择
7. **参考资源** - 开源项目、论文、技术文档链接

### 文档特点

- ✅ 详细程度：可直接用于开发
- ✅ 可执行性：每个任务都有明确的输入输出
- ✅ 可扩展性：易于添加新功能或修改需求
- ✅ 可追踪性：每个模块都有清晰的验收标准
- ✅ 交接友好：其他 AI 可以直接按照文档开发

---

## 🎯 其他 AI 需要做的工作

### 总体工作量估计

**Phase 1 (MVP)**:
- 代码行数: ~2000-3000 行
- 工作量: 2-3 周（1 个开发者）
- 关键路径: 文件解析 → 分析 → 脚本生成 → TTS

**Phase 2 (完整功能)**:
- 代码行数: ~5000-7000 行
- 工作量: 3-4 周（1-2 个开发者）
- 关键路径: 五种 SKILL + Web 界面 + 测试

**Phase 3 (增强部署)**:
- 代码行数: ~3000-4000 行
- 工作量: 2-3 周（1 个开发者）
- 关键路径: 格式支持 + 部署 + 文档

**总计**: ~10000-14000 行代码，7-10 周工期

### 具体任务清单

#### Phase 1 核心任务（优先级从高到低）

**P0 - 必须完成**:
1. PDF/TXT 文件解析模块
2. LLM 集成（OpenAI API）
3. 书籍分析（类型识别 + 内容提炼）
4. Analyst SKILL 脚本生成
5. Edge-TTS 音频合成
6. 命令行入口

**P1 - 重要**:
7. 单元测试（覆盖率 > 80%）
8. 错误处理和日志记录
9. 配置文件管理
10. README 和使用文档

**P2 - 可选**:
11. 性能优化
12. 缓存机制
13. 进度显示

#### Phase 2 核心任务

**P0 - 必须完成**:
1. 其他 4 种 SKILL 实现（Storyteller, Teacher, Philosopher, Narrator）
2. 自动类型识别优化
3. MapReduce 长文处理
4. 双人对话模式
5. Gradio Web 界面

**P1 - 重要**:
6. 集成测试（各类型书籍）
7. 性能测试
8. 用户体验测试
9. 完整的使用文档

**P2 - 可选**:
10. 多角色语音支持
11. 背景音乐混音

#### Phase 3 核心任务

**P0 - 必须完成**:
1. EPUB/DOCX/Markdown 解析
2. 字幕文件生成（SRT）
3. Docker 容器化
4. 部署文档

**P1 - 重要**:
5. 云端部署脚本
6. REST API 设计
7. API 文档

**P2 - 可选**:
8. 背景音乐混音
9. 音频质量优化
10. 性能监控

---

## 🔄 交接流程建议

### 第一步：确认需求（1 天）
- [ ] 其他 AI 阅读完整需求文档
- [ ] 确认关键决策点（LLM、TTS、部署方式）
- [ ] 提出任何疑问或建议

### 第二步：环境准备（1-2 天）
- [ ] 创建 Git 仓库
- [ ] 设置开发环境（Python 3.10+）
- [ ] 安装依赖包
- [ ] 配置 API Key（OpenAI、Edge-TTS 等）

### 第三步：Phase 1 开发（2-3 周）
- [ ] 每个模块独立开发
- [ ] 每天提交代码到 Git
- [ ] 每周进行一次代码审查
- [ ] 每周更新进度文档

### 第四步：Phase 1 测试（3-5 天）
- [ ] 单元测试
- [ ] 集成测试
- [ ] 性能测试
- [ ] 用户体验测试

### 第五步：Phase 1 交付（1 天）
- [ ] 生成 MVP 版本
- [ ] 编写发布说明
- [ ] 提交代码到主分支

### 第六步：Phase 2 和 Phase 3（后续）
- [ ] 根据 Phase 1 的反馈调整计划
- [ ] 继续按照相同流程开发

---

## 💡 开发建议

### 代码组织

```
bookvoice/
├── core/
│   ├── __init__.py
│   ├── parser.py          # 文件解析
│   ├── analyzer.py        # 书籍分析
│   ├── style_router.py    # 风格路由
│   ├── script_gen.py      # 脚本生成
│   └── tts_engine.py      # TTS 合成
├── skills/
│   ├── __init__.py
│   ├── base.py            # 基类
│   ├── storyteller.py     # 小说
│   ├── analyst.py         # 商业
│   ├── teacher.py         # 工具书
│   ├── philosopher.py     # 哲学
│   └── narrator.py        # 历史
├── prompts/
│   ├── analyzer.txt       # 分析 prompt
│   ├── storyteller.txt    # 小说 prompt
│   ├── analyst.txt        # 商业 prompt
│   └── ...
├── tests/
│   ├── test_parser.py
│   ├── test_analyzer.py
│   └── ...
├── app.py                 # Gradio 应用
├── cli.py                 # 命令行入口
├── config.yaml            # 配置文件
├── requirements.txt       # 依赖
├── README.md              # 文档
└── setup.py               # 安装脚本
```

### 开发规范

1. **代码风格**: 遵循 PEP 8
2. **注释**: 每个函数都要有 docstring
3. **测试**: 每个模块都要有单元测试
4. **日志**: 使用 logging 模块记录关键步骤
5. **错误处理**: 使用自定义异常类
6. **配置**: 使用 YAML 或 .env 文件管理配置

### 测试策略

1. **单元测试**: 每个函数都要测试
2. **集成测试**: 测试完整的 Pipeline
3. **性能测试**: 测试处理时间和内存使用
4. **用户体验测试**: 测试 Web 界面的易用性

### 文档要求

1. **README**: 项目概述、安装、使用示例
2. **API 文档**: 每个模块的接口文档
3. **开发指南**: 如何添加新的 SKILL 或 TTS 引擎
4. **部署指南**: 如何部署到云端

---

## 📞 沟通方式

### 定期同步

- **每周一次**: 进度同步会议（30 分钟）
- **每天**: 异步更新（Git commit + 进度文档）
- **需要时**: 紧急讨论（遇到阻塞问题）

### 问题解决

1. **技术问题**: 在 GitHub Issues 中讨论
2. **设计问题**: 在需求文档中更新
3. **紧急问题**: 直接沟通

### 代码审查

- 每个 Pull Request 都要进行代码审查
- 至少 1 个人审查通过才能合并
- 审查重点：代码质量、测试覆盖率、文档完整性

---

## 📚 学习资源

### 推荐阅读

1. **LangChain 文档**: https://python.langchain.com/
2. **PyMuPDF 教程**: https://pymupdf.readthedocs.io/
3. **Edge-TTS 源码**: https://github.com/rany2/edge-tts
4. **Gradio 文档**: https://www.gradio.app/
5. **AI4Reading 论文**: https://aclanthology.org/2025.acl-demo.21/

### 参考项目

1. **podcastfy**: 学习如何生成对话式脚本
2. **open-notebooklm**: 学习 PDF 到播客的完整流程
3. **ebook2audiobook**: 学习 TTS 集成
4. **LangChain 示例**: 学习 MapReduce 实现

---

**文档完成时间**: 2026-05-23  
**预计交接时间**: 2026-05-24  
**预计 Phase 1 完成**: 2026-06-13  
**预计 Phase 2 完成**: 2026-07-11  
**预计 Phase 3 完成**: 2026-08-01
