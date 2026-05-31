# activeContext — 当前焦点

> **这是最重要的文件。** 切换对话 / 重启会话后，agent 必须先读完本文件，才能知道"上次停在哪、现在该做什么"。

**最后更新**: 2026-05-25
**当前阶段**: **P2-UI-5 完成 🎉** — 5 项 Bug 修复：历史污染 / 按钮位置 / 进度模块重设计 / M4A Windows 兼容 / 逐章精读单文件

---

## 本 session 完成内容（P2-UI-5，2026-05-25）

1. **测试历史污染修复**
   - `tests/test_web.py` `client` fixture 加 `monkeypatch` 将 `web._HISTORY_FILE` 重定向到 `tmp_path`
   - `tests/conftest.py` 加 session-scoped autouse fixture，清理真实历史文件中的 `book_title="t"` 测试残留

2. **生成按钮位置下移**
   - 从上传卡片与高级配置之间移至高级配置 `</details>` 之后、进度卡片之前
   - 用户看到完整表单后再操作，体验更自然

3. **进度模块改为横向步骤轨道**
   - 删除原 6 张纵向 `.pipeline-card`（~80 行 CSS + HTML）
   - 改为 `.pipeline` 横向 track：6 个步骤 dot + 连接线，更简洁
   - `style.css` 删除 `.pipeline-list` / `.pipeline-card` 等旧样式

4. **M4A Windows 兼容性修复（0xC00D36C4）**
   - `_export_m4a_with_chapters` ffmpeg 参数：`-codec:a aac -vn` → `-map 0:a -c:a aac -b:a 128k -movflags +faststart`
   - 显式指定音频轨道、128kbps 码率、流式 faststart，解决 Windows Media Player 无法打开

5. **逐章精读改为单文件输出**
   - `core/tts_engine.py` 新增 `combine_and_export()` 公开函数
   - `core/pipeline.py` 逐章精读路径：概览 + 各章均合成到临时 MP3 → `combine_and_export` 合并为单文件（含章节标记）
   - 不再散落多个 `ch01-xxx.mp3`，一个文件可在播放器内跳章

**测试基线**：212 通过，0 失败

---

## 本 session 完成内容（P2-UI-4，2026-05-25）

1. **历史记录显示书名**（不再显示 "book.txt"）
   - `_run_pipeline` 提取 `evt.book.metadata.title` → 存入 history `book_title` 字段
   - `renderHistory` 显示 `entry.book_title || entry.book_slug`

2. **文件命名清理**
   - `_sanitize_slug` 自动剥除 `(z-library.sk)`, `(1l)`, `(epub)` 等来源标记
   - `/api/parse-preview` 从上传文件名提取 `[XX]` 国籍缩写并返回

3. **文件详情卡清理**
   - 移除底部 CIP 斜体预览文本
   - "格式" → "出版社"；出版时间始终显示
   - 作者字段自动拼接 `[国籍] 作者名`

4. **笔记输出不含废话**
   - `prompts/notes.txt`：头部加 "ONLY output Markdown" 指令，删除底部 BookVoice 署名行
   - `notes_gen.py`：新增 `_strip_preamble()` 剥除 "好的，作为一位…" 开场白

5. **完成/失败提示音**
   - 共享持久 AudioContext（首次用户点击预热，避免 suspended 问题）
   - 后台标签：Browser Notification API 弹系统通知
   - localStorage 开关 `bookvoice-sound`

6. **逐章精读模式**（`output_type="deep_chapters"`，UI 移至「解读深度」板块）
   - 新建 `prompts/chapter_detail.txt`：5 段逐章精读提示词
   - `script_gen.generate_chapter_detail()` 新函数
   - Pipeline：先概览音频（15 min），再逐章合成 ch01-xxx.mp3 等
   - UI：第 5 个「解读深度」选项「逐章精读 · 概览 + 章章深挖 · 音频+笔记」

7. **播客模式修复（CRITICAL）**
   - **根本原因**：`podcast.txt` JSON 示例中有未转义 `{` `}`，`format_map` 把 `\n "sections"` 当 key → KeyError
   - **修复**：将示例中所有 `{` → `{{`，`}` → `}}`

8. **俏皮生成中文案**
   - 「硅基生物正在凝视这本书的灵魂…」/ 「灵感如电流涌动，正在提笔挥毫…」等

9. **启动器精简**
   - 删除 `启动Web界面.bat`，只保留 `启动BookVoice.bat`（纯 ASCII，PowerShell 杀端口）

10. **深度选项联动**
    - 选「逐章精读」深度时自动隐藏「解读风格」（与播客逻辑一致）
    - JS 自动将 `output_type=deep_chapters` 写入表单

---

## 活跃架构决策

- **六种输出类型**：audio | notes | both | podcast | deep_chapters（逐章精读）
- **五种解读深度**（UI）：泛读(15-20 min) | 标准(30-45 min) | 精读(60-90 min, deep_part1+2) | 逐章精读 | 自定义
- **提示词文件**：analyzer.txt / analyzer_map.txt / overview.txt / deep_part1.txt / deep_part2.txt / chapter_detail.txt / notes.txt / podcast.txt / 五种 skill.txt
- **测试基线**：212 通过，0 失败

---

## 下一步（等用户回来）

### 优先：验收
1. 重启服务器 `启动BookVoice.bat` → http://127.0.0.1:8000
2. 确认生成按钮在高级配置下方
3. 确认进度模块显示横向步骤轨道
4. 选「逐章精读」+「M4A（含章节）」，确认只生成一个文件且播放器可跳章
5. 用 Windows 媒体播放器打开生成的 M4A，确认不再报 0xC00D36C4

### 后续候选
1. **EPUB 元数据**：pub_date / publisher 目前未从 .opf 解析，需扩展 parser.py
2. **Analyzer 并发 Map**：长书 map 阶段顺序调用，可改 ThreadPoolExecutor
3. **逐章精读 ZIP 打包**：多文件打包下载（当前分散在 output 目录）
4. **真实 PDF 端到端**：装 MinerU 跑真实 PDF

---

## 已知限制

- 逐章精读的章节音频会生成很多文件，目前只保存在 output 目录，无 ZIP 下载
- 提示音在用户**首次点击页面之后**才会生效（浏览器 AudioContext 安全策略）
- 播客模式已修复 format_map 问题，但仍依赖 LLM 输出合法 JSON（若 LLM 质量差可能解析失败）
