# techContext — BookVoice 技术栈与约束

> 本文件记录 BookVoice 用了什么技术、依赖什么、运行在什么环境。
> 引入新依赖时必须更新本文件并伴随 ADR。

---

## 主要技术栈

| 组件 | 选型 | License | 备注 |
|---|---|---|---|
| 语言 | **Python 3.10+** | - | 类型注解、match 语法 |
| LLM(主) | **DeepSeek-V3 API** | MIT (SDK) | 1 元 / 100 万 token,中文极强 |
| LLM(备) | **智谱 GLM-4-Flash** | MIT (SDK) | 完全免费 tier |
| LLM(高端) | Anthropic Claude | MIT (SDK) | opt-in,付费 |
| LLM(中转) | **OpenAI 兼容中转站** | MIT (SDK) | 用户自带 key 走 custom provider(ADR 0006) |
| PDF 解析 | **MinerU** | Apache-2.0 | 中文版式 + 扫描件 |
| EPUB | ebooklib | AGPL-3.0 → ❌ | **重新评估**(MVP 先不做 EPUB) |
| DOCX | python-docx | MIT | |
| 文本分块 | LangChain text_splitters | MIT | 仅用 splitter,不引入完整 LangChain |
| TTS | **Edge-TTS** | GPL-3 (客户端) | 仅外部调用,不构成传染(见 ADR 0005) |
| 音频处理 | pydub | MIT | 需 ffmpeg |
| ffmpeg | 系统二进制 | LGPL | 用户单独安装 |
| Web UI | Gradio | Apache-2.0 | Phase 2 才用 |
| CLI 框架 | Click | BSD-3 | |
| 终端美化 | Rich | MIT | |
| 配置 | PyYAML + python-dotenv | MIT | |
| 测试 | pytest + pytest-asyncio | MIT | |
| 类型检查 | mypy(可选) | MIT | |
| 格式化 | ruff | MIT | |

## EPUB 处理的 License 警告

⚠️ **`ebooklib` 是 AGPL-3.0**,如果项目商业化会有传染问题。

**MVP 决定**: P1 不实现 EPUB 解析。Phase 2 选择:
- A. 自己写 EPUB 解析(EPUB = ZIP + XHTML,不复杂)
- B. 用更宽松 license 的 EPUB 库(待 architect 调研)
- C. 用 MinerU 处理 EPUB(MinerU 是否支持 EPUB?待验证)

详见 `decisions/0006-epub-license-issue.md`(待写)。

## LLM 调用约定

所有 LLM provider 通过统一抽象层(`core/llm.py`):

```python
from core.llm import LLM
llm = LLM(provider="deepseek")  # 或 "glm" / "claude" / "custom"
response = llm.chat(messages, temperature=0.7)
```

支持两种协议(透明分派):
- `anthropic` 协议:DeepSeek / GLM / Claude(走 Anthropic API 兼容端点)
- `openai` 协议:custom provider(走 OpenAI Chat Completions 兼容端点,见 ADR 0006)

切换 provider 只改 config / 环境变量,业务代码不动。

**禁止**在业务代码里直接 `import openai` / `import anthropic`(只允许在 `core/llm.py` 内)。

## 运行依赖

### 必需

- **Python 3.10 ~ 3.13**(推荐 3.12)
  - ⚠️ **Python 3.14 / 3.15 暂不推荐**:`pydantic-core` `jiter` 等 Rust 扩展尚无对应 wheel,会触发本地 Rust 编译且在多数 Windows 机器上失败
  - 已在 Python 3.12.10 验证全部 P1-1 / P1-4 依赖装通
- **ffmpeg**(命令行,用户自装)
- **至少一个 LLM API key**(DeepSeek 或 GLM 都可,DeepSeek 推荐)

### 可选

- **MinerU 的模型文件**(首次运行自动下载,~1-2GB)
- **GPU**(可选,加速 MinerU,无 GPU 走 CPU 模式可用)

### 国内安装建议

中国大陆推荐使用清华镜像加速 pip:
```
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

## 平台支持

| 平台 | 状态 | 注意事项 |
|---|---|---|
| **Windows 11** | ✅ 主开发平台 | 用户当前环境 |
| Windows 10 | ✅ | |
| macOS | ✅ | |
| Linux | ✅ | |
| WSL2 | ✅ | 视为 Linux |

## 内存与性能约束

- 用户机器: 8-16GB RAM(用户已说"内存不大")
- 目标内存峰值: **< 4GB**(处理 100MB PDF 时)
- 目标处理时间: 100MB PDF **< 5 分钟**(走 DeepSeek API,网速良好)

实现这个约束的关键:
- ✅ 不跑本地 LLM(走云 API)
- ✅ MinerU 用 pipeline 模式(非 VLM 模式),CPU 可跑
- ✅ chunked streaming,不把整本书 load 进内存

## License 兼容性表

| 依赖 | License | 商业化 | 备注 |
|---|---|---|---|
| Python | PSF | ✅ | |
| DeepSeek SDK | MIT | ✅ | |
| 智谱 SDK | MIT | ✅ | |
| Anthropic SDK | MIT | ✅ | |
| OpenAI SDK | MIT | ✅ | 仅 `core/llm.py` 内用,业务代码透明 |
| MinerU | Apache-2.0 | ✅ | |
| Edge-TTS | GPL-3 | ⚠️ | 仅 client 调用,不传染(ADR 0005) |
| Gradio | Apache-2.0 | ✅ | |
| pydub | MIT | ✅ | |
| ffmpeg | LGPL | ✅ | 动态链接,系统级 |
| Click / Rich / pytest / PyYAML | MIT/BSD | ✅ | |
| **ebooklib** | **AGPL-3** | ❌ | **不用,Phase 2 评估替代** |

整体: 项目可商业化(MIT/Apache 为主)。

## 已知技术约束

### Windows 特殊性

- 路径用 `pathlib.Path`,不要硬编码 `\`
- 不要用 symlink
- subprocess 调 ffmpeg 注意编码(中文文件名 utf-8)

### LLM token 预算

DeepSeek 一本 8 万字的书:
- Map 阶段: ~10 chunk × 1500 输入 token + 500 输出 = 20000 token
- Reduce: ~5000 输入 + 2000 输出 = 7000 token
- Script Gen: ~3000 输入 + 8000 输出 = 11000 token
- **总计: ~38000 token ≈ ¥0.04**(几乎免费)

GLM-4-Flash 同等量级**完全免费**。

### MinerU 首次运行

用户第一次运行需下载 1-2GB 模型文件,需在 docs 中提示并做好等待提示。

## 不引入(明确拒绝)的依赖

- ❌ **LangChain 完整包**: 只用 text_splitters
- ❌ **LlamaIndex**: 太重,MVP 不需要
- ❌ **PyMuPDF**: AGPL-3,商业化不友好
- ❌ **业务代码直接依赖任何 LLM SDK**: 抽象层之后业务代码只通过 `core/llm.py` 调用,openai / anthropic SDK 仅在 `core/llm.py` 内 import
- ❌ **本地 LLM(Qwen 等)**: 用户内存不够
- ❌ **CrewAI / AutoGen / LangGraph**: 由 aitk 框架处理协作,业务代码无需编排引擎
