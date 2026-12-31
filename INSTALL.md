# 给安装技能的 Agent

仓库为 `https://github.com/clearlon/ai-yearbook`，技能名为 `ai-yearbook`，唯一需要安装的目录是 [skills/ai-yearbook](skills/ai-yearbook)。它包括 SKILL.md、agents、scripts、assets、references。默认跟踪 main。要复现某一版，请选对应的 Git 标签，例如 `v1.1.1`。

先确认当前宿主和用户授权。只要求安装时，不运行个人统计，不重启客户端。遇到同名目录先核对来源和版本，已有本地修改时先备份到技能发现目录之外。一次只选下面一种方式，避免多处重复安装。

## 1. 安装

**Codex** 可直接把下面这句话交给内置的 skill-installer，无需 Node.js。

```text
请安装 https://github.com/clearlon/ai-yearbook/tree/main/skills/ai-yearbook 到我的 Codex 技能目录，并运行 scripts/run.py --check 验收。
```

使用安装器脚本时，传入 `--repo clearlon/ai-yearbook --path skills/ai-yearbook`。固定版本可加 `--ref v1.1.1`。

**支持 Skills CLI 的宿主** 可以直接执行一条安装命令。下面使用 [Skills CLI](https://github.com/vercel-labs/skills) 1.13.1，需要 Node.js 22.20 或更高版本。仅运行匹配当前宿主的一条。

```sh
# Codex
npx --yes skills@1.13.1 add clearlon/ai-yearbook --skill ai-yearbook --agent codex -g -y --no-telemetry

# Claude Code
npx --yes skills@1.13.1 add clearlon/ai-yearbook --skill ai-yearbook --agent claude-code -g -y --no-telemetry
```

**其他宿主或无 Node.js** 可在临时目录执行 `git clone --depth 1 https://github.com/clearlon/ai-yearbook.git`，也可以从 GitHub 下载对应版本的源码。先检查来源和文件，再将完整的 `skills/ai-yearbook` 复制到当前宿主认可的个人技能目录，保留文件夹名。宿主没有技能目录时，直接读取其中的 SKILL.md，按绝对路径运行。不要把整个仓库放入技能目录。宿主尚未识别时，新开会话或重载技能列表。

## 2. 验收

从已安装的技能目录运行。选 Python 3.9+，Windows 可用 `py -3`。查找解释器的说明见 [SKILL.md](skills/ai-yearbook/SKILL.md)。

```sh
python3 -I -B -X utf8 scripts/run.py --check
python3 -I -B -X utf8 scripts/check_first_run.py
```

第一条检查文件和环境。第二条在临时用户目录测试，既不读取本人的聊天记录也不下载依赖。用户要求样例时运行 `python3 -I -B -X utf8 scripts/run.py --demo`，不允许下载依赖时加 `--offline`。检查九张图片、压缩包和网页。返回安装位置、版本和验证结论。

只有用户要求生成个人报告时才按 SKILL.md 运行 `python3 -I -B -X utf8 scripts/run.py --local`。不将演示数据当作本人数据。豆包客户端导出和元宝网页读取另需用户明确要求。

## 3. 升级和回退

- 由 Skills CLI 安装时，先核对同名技能的来源，检查本地修改，仅升级本技能。
  ```sh
  npx --yes skills@1.13.1 check ai-yearbook -g
  npx --yes skills@1.13.1 update ai-yearbook -g -y
  ```
- 由 Codex 安装器或手动复制时，先在临时目录取得目标版本，检查变更并运行自检。将原目录移到技能目录之外的备份位置，再放入新版。不要在旧目录上直接覆盖，避免残留文件。
- 升级后再次执行第 2 步，验证失败则恢复原目录。仅按用户要求升级，不设置后台任务。任何升级都不应改动聊天记录或已生成的年报。
