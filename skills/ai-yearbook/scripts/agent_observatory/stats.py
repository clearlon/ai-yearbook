from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

_SYSTEM_PREFIXES = (
    "<cb_summary>",           # WorkBuddy 对话压缩摘要（含历史工具调用与日志）
    "<heartbeat>",            # 定时心跳
    "<turn_aborted>",         # 中断事件
    "<external_codex_apps",   # 客户端打开页面占位
    "<local-command-",        # Claude Code 斜杠命令回显
    "<command-name>",
    "Side conversation boundary",
    "User activated the skill",
)
_AUTOMATION_ROLE = re.compile(r"^你是.{0,80}(?:agent|Agent|助手)")
_TEMPLATE_MIN_REPEAT = 5
_TEMPLATE_MIN_LEN = 60

_AUTOMATION_TRIGGER = re.compile(
    r"^\s*(?:<heartbeat>|你是.{0,160}(?:agent|Agent|助手)|(?:监控任务|巡检|定时任务|任务：)"
    r"|Automation:\s*.+Automation ID:)"
)
_SYSTEM_ORIGINS = {"system_trigger"}


def automation_conversations(rows: list[dict]) -> set[str]:
    """按会话识别自动监控/定时任务：任一条 user 轮是自动触发提示词，或来源标记 system_trigger。"""
    found: set[str] = set()
    for row in rows:
        cid = row.get("conversation_id", "")
        if not cid:
            continue
        if row.get("role") == "user" and _AUTOMATION_TRIGGER.match(row.get("content", "")):
            found.add(cid)
        metadata = row.get("metadata") or {}
        if metadata.get("origin") in _SYSTEM_ORIGINS or metadata.get("originator") in _SYSTEM_ORIGINS:
            found.add(cid)
    return found


# 这些 Markdown 头不是本人写的，但他的真实请求在最后一个 "## My request" 之后
_MD_WRAPPED_HEADS = (
    "# Files mentioned by the user",
    "# Files pasted by the user",
    "# Response annotations",
    "# Selected text",
)
_BLOCK_TAGS = (
    "in-app-browser-context", "teammate-message", "task-notification", "subagent_notification",
    "external_browser_tabs", "conversation_history_summary", "happy-system",
    "cooperative_subagent_instruction", "realtime_delegation", "external_goal_objective",
)
_BLOCK = re.compile("|".join(rf"<{tag}\b[^>]*>[\s\S]*?</{tag}>" for tag in _BLOCK_TAGS), re.I)
_OPEN_TAG = re.compile(r"</?[a-z_][a-z0-9_-]*\b[^>]*>")
_MY_REQUEST = re.compile(r"##\s*My request[^\n]*:\s*\n?")
_QUOTE_TAIL = re.compile(r"</message_quote>\s*([\s\S]+)$")
_ANSWER = re.compile(r'"answer"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _squash(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def personal_text(text: str) -> str:
    """本人实际敲进去的文字：保留英文原话，剥掉客户端注入、引用回显与界面占位。"""
    if not text:
        return ""
    body = text.lstrip()
    if body.startswith(_SYSTEM_PREFIXES) or _AUTOMATION_ROLE.match(body):
        return ""
    # 交互问答的选择项：只取他选中的答案
    if body.startswith("<send_user_message_question_reply"):
        answers = _ANSWER.findall(body)
        if not answers:
            return ""
        return _squash("；".join(re.sub(r"\\(.)", r"\1", item) for item in answers))
    # goal 模式的目标文本是他写的
    if body.startswith("<external_goal_objective"):
        return _squash(re.sub(r"</?external_goal_objective[^>]*>", " ", body))
    # 引用回复：只取引用块之后的本人文字
    if body.startswith("<message_quote"):
        tail = _QUOTE_TAIL.search(body)
        if not tail:
            return ""
        body = tail.group(1)
    # 附件清单 / 引用选区 / 响应批注：正文在最后一个 My request 之后
    if body.startswith(_MD_WRAPPED_HEADS):
        marks = list(_MY_REQUEST.finditer(text))
        if not marks:
            return ""
        body = text[marks[-1].end():]
    # 任务通知（脱敏后标签残缺）与长文引用不是本人发言
    if body.startswith("<ta") or body.startswith("@long-text"):
        return ""
    body = _BLOCK.sub(" ", body)
    body = _OPEN_TAG.sub(" ", body)
    body = re.sub(r"@image#\d+:\S+", " ", body)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", body)
    return _squash(body)


def real_user_texts(rows: list[dict]) -> list[tuple[dict, str]]:
    """人工会话里的本人发言：返回 (原始行, 还原文字)。空壳与重复长模板整条丢弃。"""
    user_rows = [row for row in rows if row.get("role") == "user"]
    raw_counts = Counter(_squash(row.get("content", "")) for row in user_rows)
    templates = {
        content for content, count in raw_counts.items()
        if count >= _TEMPLATE_MIN_REPEAT and len(content) >= _TEMPLATE_MIN_LEN
    }
    found: list[tuple[dict, str]] = []
    for row in user_rows:
        if _squash(row.get("content", "")) in templates:
            continue
        cleaned = personal_text(row.get("content", ""))
        if cleaned:
            found.append((row, cleaned))
    return found


def validated_rows(data):
    """Require consistent records in every device shard before publishing."""
    machines = data / "machines"
    if machines.resolve() != machines:
        raise ValueError("unexpected_machines_link")
    rows = []
    for folder in sorted(machines.iterdir()):
        if not folder.is_dir():
            continue
        shard = folder / "messages.jsonl"
        if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", folder.name):
            raise ValueError("invalid_machine_dir")
        if shard.resolve() != shard:
            raise ValueError("unexpected_shard_link")
        if not shard.is_file():
            raise ValueError("missing_semantic_shard")
        before = len(rows)
        with shard.open(encoding="utf8") as source:
            for line in source:
                row = json.loads(line)
                if (row.get("machine_id") != shard.parent.name
                        or row.get("role") not in ("user", "assistant")
                        or row.get("content_hash") != hashlib.sha256(row["content"].encode()).hexdigest()):
                    raise ValueError("invalid_semantic_shard")
                rows.append(row)
        if len(rows) == before:
            raise ValueError("empty_semantic_shard")
    if not rows:
        raise ValueError("no_semantic_shards")
    return rows


_MOVE_RULES = (
    ("短确认", "≤8 字的确认、继续、执行",
     re.compile(r"^(?:确认执行|确认开始排查|确认|继续完成任务|继续|直接做；?|执行|启动训练|开始执行|好的?|ok|可以|收到|嗯|是|对|push|hi|1|yolo|/login|/model|/yolo)[。.!！~]*$", re.I)),
    ("纠偏", "不对、有问题、错了、重新、撤销、回退",
     re.compile(r"不对|不是这|有问题|错了|不是这样|不行|回退|撤销|恢复原|改回|看不到|没生效|还是.{0,6}(?:报错|失败|不行|没)|越改越|重新|重做")),
    ("追问", "为什么、是不是、怎么、哪些、？",
     re.compile(r"为什么|为何|是不是|怎么|如何|哪些|哪个|能不能|有没有|是否|多少|吗[?？]?|呢[?？]?|[?？]")),
    ("交付", "上线、发布、同步、提交、验收、push",
     re.compile(r"上线|发布|同步|提交|commit|交付|验收|push|部署|deploy|归档|交接", re.I)),
    ("划线", "不要、必须、只能、至少、禁止",
     re.compile(r"不要|别(?:再|把|用|动|改|删|发)|必须|一定要|只能|禁止|不能|只要|至少|不许|不用")),
    ("下令", "帮我、给我、请、直接、检查、启动",
     re.compile(r"^\s*(?:帮我|给我|请|麻烦|直接|执行|做|改|看|检查|跑|写|删|拉|给|把|用|安装|启动|继续|查|整理|打开|生成|导出|创建|修复|优化)")),
)
_MOVE_OTHER = ("陈述", "给背景、方案、规格或无显式疑问、指令词的描述")
