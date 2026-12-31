# AI 聊天年报 · AI Yearbook

把一年里发给 AI 的消息，做成九张适合手机阅读的年报。可以看哪几个月换了主力 Agent、哪一天聊得最晚，以及一年中有多少天用过 AI。

**[安装与升级](INSTALL.md) · [报告示例](docs/preview.jpg) · [数据支持](skills/ai-yearbook/references/inputs.md) · [版本记录](CHANGELOG.md)**

## 把这句话发给你的 Agent

```text
请从 https://github.com/clearlon/ai-yearbook 按 INSTALL.md 安装 ai-yearbook，检查环境并用演示数据验证。验证后，只读统计我这台电脑上支持的记录，生成今年的 AI 聊天年报，给我本地 HTML 和九张高清图。不要上传数据。
```

需要能在你电脑上读文件、运行命令的 Agent。只想试试效果时，告诉它「只安装并用演示数据预览，不读取我的聊天记录」。已有同名技能时请让 Agent 先确认来源，保留本地修改。

![用演示数据生成的 AI 聊天年报九宫格](docs/preview.jpg)

*上图为合成数据，包含可选专题。每张图片为 1080 × 1440 像素，按阅读顺序编号。*

## 能读哪些记录？

| 来源 | 处理方式 |
| --- | --- |
| Codex、Claude Code（含 Opus）、Kimi、Kimi Code、WorkBuddy | 从当前用户的指定记录目录读取，按北京时间统计本人有效发言 |
| 腾讯元宝 | 自动识别专用目录的 JSON 或 ZIP，也可[本人登录后自动读取网页历史](skills/ai-yearbook/references/yuanbao.md)（实验性，仅限能加载的会话） |
| 豆包 | 使用已有导出表。需要更新时，可明确要求从本人已登录的 Mac 客户端[导出聊天记录](skills/ai-yearbook/references/doubao.md) |
| Cursor、ChatGPT、Gemini CLI、OpenCode 等 | 需要本人已有的[标准化分片](skills/ai-yearbook/references/inputs.md)，不直接扫描这些应用 |
| 微信对比、破防分析、费用 | 按需读取同年汇总、已复核统计或账本。缺少时分别展示消息量、活跃时段和消息长度 |

当前年统计到今天，也可以指定往年。多端历史清理、客户端格式和文件权限会影响覆盖范围。结果目录的 `coverage.json` 会列出各来源的状态。没有可用发言时，程序会提示检查数据。

## 安装后这样说

- 「帮我生成 2025 年的 AI 聊天年报。」
- 「帮我自动读取腾讯元宝网页版的历史，和本机其他 Agent 一起生成今年的年报。我会在新窗口登录。」
- 「在 Mac 上给我再生成九张实况照片，保留本地文件即可。」
- 「从原仓库升级 ai-yearbook，保留我的修改，再用演示数据自检。」

默认输出到用户下载目录，包括离线网页、九张 PNG、图片 ZIP 和数据覆盖说明。重复运行会新建目录。实况照片是可选的九对 JPG 与 MOV，需要 macOS、Xcode 命令行工具、FFmpeg、Playwright 和 Chromium。

## 数据和网络

统计在本机运行，无需模型 API 密钥。安装技能、下载缺少的依赖、主动导出豆包或读取元宝网页时需要联网。可以指定离线生成。年报脚本不上传聊天记录，渲染器只接收汇总数据和选定文案。使用第三方 Agent 时，请先确认其文件权限和数据处理设置。

豆包归档包含双方文字，请保存在私有目录。公开图片前请检查金额、时间、短语和其他个人信息。反馈问题时，请只提供系统版本、错误类型和复现步骤，不要附上真实会话、导出表或登录信息。

## 维护与素材

[AGENTS.md](AGENTS.md) · [安装说明](INSTALL.md) · [发布检查清单](docs/maintaining.md) · [技能入口](skills/ai-yearbook/SKILL.md)

本仓库供用户安装并在本机生成自己的年报。品牌图标来自 [LobeHub Icons](https://github.com/lobehub/lobe-icons)，保留[原许可](skills/ai-yearbook/assets/icons.svg)。产品名称与商标归各自权利人所有。外币换算使用内置历史月均汇率，详情见[费用口径](skills/ai-yearbook/references/inputs.md)。

---

⭐ 如果 AI Yearbook 帮你回顾了和 AI 一起走过的这一年，欢迎[在 GitHub 上点个 Star](https://github.com/clearlon/ai-yearbook)。
