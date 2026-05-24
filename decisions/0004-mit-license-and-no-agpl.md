# 0004 - 项目 License 选 MIT,严禁引入 AGPL/GPL 依赖

- **Status**: Accepted
- **Date**: 2026-05-23
- **Deciders**: 用户 + Claude

## Context and Problem Statement

BookVoice 即将开源到 GitHub,**用户明确说"目前自用和分享,后续可能商业化"**。License 选择会影响:
- 项目自身能否自由演进
- 引入的依赖能否合法用
- 未来商业化的法律边界

需要确定项目 License + 依赖白名单规则。

## Decision Drivers

- ✅ 上传 GitHub 公开
- ✅ 未来可能商业化(SaaS / 商业产品)
- ✅ 不希望"传染性 License"限制未来选择
- ✅ 接受贡献者参与(license 不能反贡献)

## Considered Options

### 项目自身 License
1. **MIT** — 最宽松,标作者名即可商用
2. **Apache-2.0** — 类似 MIT,多专利保护
3. **GPL-3.0** — 强 copyleft
4. **AGPL-3.0** — 最强 copyleft,SaaS 也传染
5. **BSD-3** — 类似 MIT

### 依赖 License 政策
- A. 允许所有 OSI License
- B. 只允许 MIT/Apache/BSD/ISC/MPL
- C. 严格禁止 AGPL,允许 GPL(动态链接 only)
- D. 严格禁止 AGPL 与 GPL

## Decision Outcome

### 项目 License: **MIT**

### 依赖政策: **白名单 + 黑名单**

**✅ 允许**:
- MIT
- Apache-2.0
- BSD(2/3 clause)
- ISC
- MPL-2.0(模块级 copyleft,可接受)
- Python Software Foundation License
- LGPL(动态链接 OK,如 ffmpeg)

**❌ 禁止**:
- AGPL-3.0(包括以前的 1.0/2.0)
- GPL-3.0(整库链接;客户端调用模糊地带见 ADR 0005)
- 任何含"network use is distribution"条款的 license
- 任何"viral"许可证不在白名单内的

**⚠️ 例外**:
- **Edge-TTS 客户端(GPL-3)**: 仅外部进程调用 Azure 公共服务,不修改源码,不构成传染 — 见 ADR 0005

### 理由

- MIT 是最被广泛接受的 OSS license,贡献者熟悉,商业化友好
- Apache-2.0 也可,但 MIT 更简短直接;BookVoice 不涉及专利风险
- 严禁 AGPL 因为 SaaS 部署会被传染(BookVoice 未来可能做云端)
- 严禁 GPL 因为商业产品不希望强 copyleft
- LGPL 动态链接 OK(ffmpeg 案例)

### 正面后果

- ✅ 商业化路径完全自由
- ✅ 贡献者门槛低
- ✅ GitHub SEO 友好(MIT 项目可见度高)
- ✅ 与 aitk 框架 license 一致

### 负面后果 / 取舍

- ❌ 拒绝了 ebooklib(AGPL)→ EPUB 支持推迟,Phase 2 重新评估替代
- ❌ 拒绝了 PyMuPDF(AGPL)→ 用 MinerU(Apache-2.0)替代
- ❌ MIT 不强制衍生项目也开源,可能被"抄走闭源" — 接受,这是 MIT 文化

## 实施细节

- `LICENSE` 文件: MIT 标准文本
- 每个新依赖加入前,architect agent 检查 license,**写明在 `techContext.md` 表格里**
- `decisions/` 必须有对应 ADR 解释 license 例外(如 Edge-TTS)

## Pros and Cons of the Options

### MIT
- ✅ 最宽松,商业化无忧
- ❌ 不阻止"抄走闭源"

### Apache-2.0
- ✅ 类似 MIT,多专利保护
- ⚠️ NOTICE 文件要求略繁琐

### GPL/AGPL
- ❌ 违反用户商业化考虑

### BSD-3
- ✅ 等同 MIT
- ⚠️ 较少使用,对贡献者略陌生

## Links

- MIT License 全文: https://opensource.org/license/mit
- AGPL 解释: https://opensource.org/license/agpl-v3
- ADR 0005: Edge-TTS GPL 例外说明
- aitk 项目 license: MIT(一致)
