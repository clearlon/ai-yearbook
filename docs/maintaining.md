# 发布与升级

只在独立仓库的 `skills/ai-yearbook` 开发。不要从个人安装目录整包回拷，也不要在此保存真实输入和报告。

1. 在独立分支修改代码，更新 SKILL.md 的 metadata.version 和 CHANGELOG.md。新增数据来源时同步更新统计清单、说明和合成测试。
2. 在仓库根目录执行以下命令。所有输入均为模拟数据。渲染检查须有可用浏览器，豆包页面解析模拟须有 Node.js。元宝网页模拟须有 Playwright 和 Chromium，检查无跳过项。
3. 仅使用演示模式更新预览，确认每页有「演示数据」。检查暂存差异、账号信息、日志、凭据、用户路径、图片和导出表。不得推送个人数据、运行缓存或私有项目历史。
4. 验证通过后推送 main，并为对应提交创建新的 `v主版.次版.修订号` 标签，单独推送该标签。保留旧标签，便于按版本安装或回退。
5. 从公开地址安装到空白目录并运行自检，再通知用户升级。安装位置和版本应与目标提交一致。

```sh
python3 -I -B -X utf8 skills/ai-yearbook/scripts/run.py --check
python3 -I -B -X utf8 skills/ai-yearbook/scripts/check_first_run.py --png
python3 -I -B -X utf8 skills/ai-yearbook/scripts/check_doubao.py -v
python3 -I -B -X utf8 skills/ai-yearbook/scripts/check_yuanbao.py -v
python3 -I -B -X utf8 skills/ai-yearbook/scripts/run.py --demo --offline
git diff --cached --check
git diff --cached
gitleaks dir --redact .
```

改动实况功能时，在 Mac 额外使用 `--demo --offline --live` 验证九组配对。桌面导出集成测试仅在本人明确授权后执行，严禁将真实测试归档加入仓库。
