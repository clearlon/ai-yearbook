"""Only known local record roots, or previously normalized machine shards."""
import sqlite3
from . import adapters, collect, doubao, stats, yuanbao
from .privacy import exclude_local_sessions
from .sources import AGENT_SOURCES


def native(home, doubao_csv=None, only_doubao=False, yuanbao_path=None, only_yuanbao=False, yuanbao_web=None):
    loaders = [
        (("codex",), lambda: collect.collect_codex(home)),
        (("claude-code",), lambda: adapters.claude(home / ".claude", "claude-code")),
        (("claude-opus",), lambda: adapters.claude(home / ".claude-opus", "claude-opus")),
        (("kimi", "kimi-code"), lambda: adapters.kimi(home)),
        (("workbuddy",), lambda: adapters.exclude_deleted(home / ".workbuddy", collect.collect_workbuddy(home))),
        (("doubao",), lambda: doubao.collect_doubao(home, doubao_csv)),
        (("yuanbao",), lambda: yuanbao_web or yuanbao.collect_yuanbao(home, yuanbao_path)),
    ]
    records, inventory = [], {}
    for names, load in loaders:
        if (only_doubao and names != ("doubao",)) or (only_yuanbao and names != ("yuanbao",)):
            continue
        collect.failures.clear()
        try:
            result = load()
            batches = result if len(names) > 1 else {names[0]: result}
            for name in names:
                rows, meta = batches[name]
                issues = dict(collect.failures)
                if name == "yuanbao" and yuanbao_web:
                    issues["visible_history_only"] = 1
                if meta.get("read_errors"):
                    issues["unreadable"] = meta["read_errors"]
                if meta.get("status") == "history_only":
                    issues["history_only"] = 1
                inventory[name] = {"files": meta["files"], "issues": issues}
                if name == "yuanbao":
                    inventory[name].update(input="web" if yuanbao_web else "export",
                                           skipped_nontext=meta["skipped_nontext"])
                records.extend(rows)
        except (OSError, ValueError, RuntimeError, sqlite3.Error, TypeError,
                KeyError, IndexError, AttributeError, OverflowError):
            for name in names:
                inventory[name] = {"issues": {"unreadable": 1}}
    return records, inventory


def prepare(home, data=None, supplement=None, *, doubao_csv=None, only_doubao=False, yuanbao_path=None, only_yuanbao=False, yuanbao_web=None):
    if data is None:
        rows, inventory = native(home, doubao_csv, only_doubao, yuanbao_path, only_yuanbao, yuanbao_web)
        if (yuanbao_path or only_yuanbao or yuanbao_web) and not any(r["source"] == "yuanbao" for r in rows):
            raise ValueError("指定的元宝数据没有可识别的带时间本人发言，请检查格式和登录状态。")
        if doubao_csv and (not inventory["doubao"].get("files") or inventory["doubao"]["issues"]):
            raise ValueError("指定的豆包表无法可靠解码，请检查格式。")
        if supplement:
            # Supplement only other products. Never add a second copy of a native history.
            native_names = set(inventory)
            rows.extend(row for row in stats.validated_rows(supplement)
                        if row.get("source") in AGENT_SOURCES and row["source"] not in native_names)
            for name in AGENT_SOURCES:
                if name not in native_names:
                    inventory[name] = {"issues": {}, "imported": True}
    else:
        rows = stats.validated_rows(data)
        inventory = {k: {"issues": {}} for k in AGENT_SOURCES}
    exclude_local_sessions(rows, home)
    unique = []
    ids, seen = set(), set()
    for r in rows:
        name = r.get("source")
        source = name if name in AGENT_SOURCES else "unknown"
        entry = inventory.setdefault(source, {"issues": {}})
        if r["role"] != "user" and data is None:
            continue
        prefix = (r.get("machine_id"), name, r.get("conversation_id"), r["role"])
        mid = r.get("message_id")
        key = (*prefix, r.get("timestamp"), r["content_hash"])
        if (mid and (*prefix, mid) in ids) or key in seen:
            continue
        if mid:
            ids.add((*prefix, mid))
        seen.add(key)
        if r["role"] == "user":
            entry["decoded"] = entry.get("decoded", 0) + 1
            if (r.get("metadata") or {}).get("timestamp_source") or not r.get("timestamp"):
                entry["estimated"] = entry.get("estimated", 0) + 1
        unique.append(r)
    return unique, inventory


def summarize(inventory, counts):
    for name, item in inventory.items():
        item["messages"] = counts[name]
        if not counts[name]:
            item["status"] = ("no_matching_prompts" if item.get("decoded", 0) > item.get("estimated", 0)
                              else "unavailable")
        else:
            item["status"] = "partial" if item.get("issues") or item.get("estimated") else "ok"
    return inventory
