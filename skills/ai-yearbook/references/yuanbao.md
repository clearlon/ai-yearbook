# 腾讯元宝聊天记录与年报

## 网页自动读取（实验性）

用户明确要求从腾讯元宝读取本人历史时，先确认当前环境能打开本人可操作的窗口。此功能需要联网和 Playwright 完整版 Chromium。按需安装到独立缓存。普通年报、安装自检与演示均不会登录元宝。

在技能目录运行。用户只要求试读时执行第一条。明确要出年报时直接选第二条或第三条，避免重复登录。

```sh
python3 -I -B -X utf8 scripts/run.py --check-yuanbao
python3 -I -B -X utf8 scripts/run.py --local --export-yuanbao
python3 -I -B -X utf8 scripts/run.py --yuanbao-only --export-yuanbao
```

1. 请本人在新窗口登录[腾讯元宝](https://yuanbao.tencent.com/)，展开左侧历史列表。等待上限 3 分钟。不要让用户发送验证码、二维码、账号信息、浏览器文件或网络日志。
2. 脚本自动滚动侧栏，按会话编号去重，依次打开本站对应页面，只解析页面正常加载的会话详情。运行期间请勿切换账号或关闭窗口。试读最多取侧栏前 5 个会话，终端只显示数量，不生成年报。
3. 窗口结束后关闭临时浏览器。每次独立登录。脚本不读取日常浏览器配置，不保存登录状态或原始聊天归档。网页读取与本地元宝导入二选一。不可与 `--offline`、`--data`、`--demo` 同用。
4. 网页只能覆盖当前能加载的历史。检查 `coverage.json` 的 `sources.yuanbao`，其中 `input=web`、`files` 为成功解析的会话数，`messages` 为指定年份有效发言数。网页有匹配发言时始终标记 `partial` 和 `visible_history_only`。向用户说明实际读取的范围，不宣称已获取全部历史。

无法登录、网站要求验证、权限不足、会话不匹配、检测到缺页或网页格式不兼容时，停止并说明原因。不要绕过验证或改用客户端私有数据库。已有本人导出时可改用下方方式。

## 离线文件

```sh
python3 -I -B -X utf8 scripts/run.py --local --yuanbao "/path/to/yuanbao.zip" --offline
python3 -I -B -X utf8 scripts/run.py --yuanbao-only --yuanbao "/path/to/chat.json" --year 2025 --offline
```

- 支持单会话 JSON、含多个 JSON 的 ZIP 或只放元宝导出的专用目录。日常 `--local` 默认检查当前用户主目录下的 `.local/share/ai-yearbook/yuanbao/`。目录仅读取第一层，不跟随符号链接。不要传下载目录或包含附件、凭据的混合目录。
- 支持元宝详情的 `convs`，读取 `speaker`、`createTime` 和 `speechesV2` 的文字块或 `displayPrompt`。也支持含 `platform=yuanbao` 或 `metadata.platform=yuanbao` 的标准化 `messages` 格式，需有角色、逐条时间和正文。单份 JSON 上限 32 MiB，单个 ZIP 内读取的 JSON 合计上限 256 MiB，不解压到磁盘。
- 只统计本人带有效时间的文字，按北京时间归属，排除助手回复、纯附件和重复发言。缺少时间不以文件修改时间代替。解析不全时报告 `issues.unreadable`，无法识别指定输入时终止。不要把同一会话的不同转换版本混放。

## 验证

运行 `python3 -I -B -X utf8 scripts/check_yuanbao.py -v`。使用合成数据和隔离浏览器，所有模拟网页请求在本地拦截。若无 Playwright，网页测试会跳过。发布前应在有 Chromium 的环境运行并确认没有跳过。真实登录验收须由账号本人操作，核对试读数量即可，无需提供聊天正文。

格式参考 [Chat Export Toolkit 元宝样例](https://github.com/gandli/chat-export-toolkit/tree/main/fixtures/yuanbao) 和 [OpenCLI 元宝网页说明](https://opencli.info/docs/adapters/browser/yuanbao.html)。网页布局和字段可能变化。
