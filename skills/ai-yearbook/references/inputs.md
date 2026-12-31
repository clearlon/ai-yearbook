# 数据与导出

导出豆包、离线重建、选择临时消息表与完整性校验，见 [豆包聊天导出与年报接入规范](doubao.md)。

## 模式与边界

所有模式随技能运行，无需克隆项目。以当前用户为范围。年份支持 2000 至 2100，真实数据不能选择未来年份。当前年截至今天，历史年截至年末。窗口范围不代表记录齐全。

| 方式 | 读取范围 |
| --- | --- |
| `--local` | 下列明确入口，仅读取本人可识别的文字发言 |
| `--data DIR` | 本人已有的 `DIR/machines/*/messages.jsonl`，逐条验证机器标识、角色和内容哈希 |
| `--local --supplement DIR` | 本机原生入口，加上分片中原生入口以外的已知产品。原生产品即使缺记录也不会再从分片重复加入。需要完整多设备视图时单用 `--data` |
| `--demo` | 在临时目录构造模拟文件、账本和汇总。核对预期量后删除临时源。不能与个人输入混用 |

本机入口基于当前用户主目录。

| 产品 | 只读位置 |
| --- | --- |
| Codex | `.codex/sessions`、`.codex/archived_sessions` 下的 rollout JSONL。压缩文件需要本机 zstd |
| Claude Code、Opus | `.claude`、`.claude-opus` 下的 projects 和 history.jsonl，按会话补缺 |
| Kimi、Kimi Code | `.kimi`、`.kimi-code` 下的 sessions 和 user-history。合并镜像记录，排除仅有文件时间的输入 |
| WorkBuddy | `.workbuddy/projects` 会话和 `.workbuddy/workbuddy.db` 的会话删除标记 |
| 腾讯元宝 | `.local/share/ai-yearbook/yuanbao/` 下的 JSON 和 ZIP。本人明确要求后也可[登录网页自动读取](yuanbao.md) |
| 豆包 | `.local/share/agent-interaction-observatory/raw/doubao/messages.csv`。需要桌面端已导出的可见文字表，列为 `conversation_id,message_id,sender,ts,text`，发件人「我」，时间为 Unix 秒 |

沿用本机已有的 `.local/share/agent-interaction-observatory/local-only-sessions.json` 排除名单。自动任务、助手、子代理、时间不可靠的记录不计。自然日用于活跃天数，夜间按早上 6 点换日，凌晨显示实际日期。Kimi 与 Kimi Code、Claude Code 与 Opus 在主力统计中分别合并。

另有 17 个来源标识可从已有规范分片补充，包括 Cursor、QClaw、OpenClaw、DeepSeek DSH、Trae、Trae 国内版、CodeBuddy、Gemini CLI、Copilot CLI、OpenCode、Cline、Roo Code、Kilo Code、ChatGPT、Claude Chat、DeepSeek Chat 和 local-export。这不代表可以打开这些产品的本机数据库。不要搜索整盘、浏览器、附件、凭据库或其他人的目录。历史清理、系统权限和客户端格式变更都会影响覆盖。

## 按需专题

只有用户明确要求且提供相应文件时才添加参数。可以组合使用。路径含空格时加引号。

| 参数 | 文件与口径 | 缺少有效数据时 |
| --- | --- | --- |
| `--wechat FILE` | 仓库外同年微信汇总 snapshot.json，沿用观测站格式。私聊、群聊与 AI 数据取同一批次，仅使用每月条数。微信为零时不计算倍数 | AI 月度趋势 |
| `--review FILE` | 已发布的 derived/frustration-snapshot.json。仅使用事件、月份、等级和提问量，不使用外部自由文本 | 活跃时段 |
| `--quote` | 同时需要 `--data DIR --review FILE`。按 DIR/reviews/frustration.json 复核摘要与原分片精确匹配，最多七字且至少两个事件出现，禁用模型推理 | 省略短语 |
| `--costs FILE` | 已确认的 expenses/ledger.json，账单格式与看板一致。按实际净支出计入充值、扣除退款、排除余额消费和日期待确认项。附带 ECB 月均汇率，超出范围时沿用最近月份并标明估算 | 消息长度 |

支持 `--motto`、`--compare-note`、`--history-note` 自定义封面、对比和主力页短句。建议控制在 22 个汉字内。HTML 含所选汇总和短句，请先查看后决定是否分享。

## 运行环境

- HTML 只需 Python 3.9+ 标准库。PNG 需要可显示中文的字体。脚本优先检测现成 Playwright 与 Chromium，其次使用本机 Chrome、Edge 或 Chromium 的临时空白配置，逐页渲染后清理。上述环境都不可用时，允许联网才在用户缓存 `.cache/ai-yearbook` 准备独立虚拟环境，仅下载渲染依赖。使用 `--offline` 禁止下载。渲染页只接收汇总数据和选定短句。
- 离线机器可提前在独立环境安装 `python -m pip install playwright==1.58.0` 和 `python -m playwright install chromium --only-shell`。使用该环境的 Python 调用本技能。Linux 还需满足 Chromium 的系统库要求。技能不改系统 Python 或安装系统包。
- 实况需可用的 Playwright 与 Chromium、macOS、Xcode 命令行工具和支持 libx264 的 FFmpeg。九对文件在 `Live/`，每段无声 3 秒，30 帧/秒。保留同名配对。仅做本地验证，不导入照片图库。
- 结果默认在 `~/Downloads/AI年报-年份-个人` 或 `~/Downloads/AI年报-年份-演示`，重复运行自动编号。可用 `--output DIR` 指定全新仓库外目录。
- `coverage.json` 的 messages 表示当年有效本人发言，decoded 为过滤前可解码输入量。ok 表示此次读取成功，partial 表示有遗漏，unavailable 表示不可用，no_matching_prompts 表示未找到本年度符合条件的发言，disabled 表示未启用。不要把不可用解释为从未使用。
- 退出码 0 代表请求的导出已通过检查。参数错误或渲染依赖不足可返回 2，先检查控制台和是否保留了 HTML 或 PNG。其他失败检查数据路径、权限和格式，修复后选用新目录重试。

## 首次使用和恢复

在技能目录执行下列命令。若 Python 命令有差异，使用同一个可用解释器替换。检查通过后，实际年报只需运行一次 `scripts/run.py --local`。没有指定模式时默认统计本人本机。

| 检查命令 | 验证范围 |
| --- | --- |
| `python3 -I -B -X utf8 scripts/run.py --check` | 检查脚本、资源和本机工具，既不读取会话也不下载，不验证登录态或渲染能力 |
| `python3 -I -B -X utf8 scripts/check_first_run.py --png` | 在空白的临时用户目录中模拟首次使用，检查无记录、只有一条记录、九张图片、重复运行与缺失资源。不联网，无浏览器时去掉 `--png` 检查 HTML |
| `python3 -I -B -X utf8 scripts/run.py --demo --offline` | 用合成的八类记录和专题汇总运行完整流程，保留有演示标识的成品 |
| `python3 -I -B -X utf8 scripts/check_yuanbao.py -v` | 检查元宝导入、去重和年报。模拟网页需 Playwright 与 Chromium |
| `python3 -I -B -X utf8 scripts/check_doubao.py` | 只用合成记录检查豆包分页、字段解析、归档与校验。页面解析模拟需要 Node.js |

- 文件缺失时先检查是否只解压了部分内容，或选错了同名目录。使用完整的原始技能文件夹，不能自行编造缺失的资源。
- 个人记录为空时核对本人账户、所选年份、客户端历史和读权限。只使用豆包且缺少表格时，按豆包导出规范操作。只有某个来源不全时，说明影响并保留其他来源的结果。
- 生成图片失败时保留 HTML。核对本机中文字体、浏览器和目录写权限。可改用有 Playwright 与 Chromium 的 Python 重新运行，保持用户选择的年份、专题和离线要求。默认输出会自动编号，避免覆盖。若已成功导出豆包，重试时改用已校验的完整 `--doubao-csv`，不再次重启客户端。
- 首次使用实况时检查 `xcrun --find swiftc` 和 `ffmpeg -encoders` 中的 libx264。实况失败时先核对并交付成功的静态内容，说明缺少的产物。
