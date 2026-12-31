"""Read-only export of the account owner's Doubao conversations to a new local directory."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from agent_observatory.doubao import visible

TZ = timezone(timedelta(hours=8))
MESSAGES = "chat_name conversation_id time ts sender message_id msg_index content_type block_types text".split()
CHATS = "idx title conversation_id conversation_type message_count first_time last_time file".split()
csv.field_size_limit(16 * 1024 * 1024)


class Invalid(Exception):
    """Static error messages only. Never interpolate user content or server responses."""


def require(ok, note="数据结构不完整，未生成正式导出。"):
    if not ok:
        raise Invalid(note)


def identifier(value):
    value = str(value)
    require(re.fullmatch(r"[0-9]{1,40}", value))
    return value


def clock(ts):
    return datetime.fromtimestamp(int(ts), TZ).strftime("%Y-%m-%d %H:%M:%S")


def regular(path):
    require(path.resolve() == path and path.is_file(), "输入文件不存在或经过链接。")
    return path


def table(path, fields):
    with regular(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == fields, "CSV 列与豆包导出规范不符。")
        for row in reader:
            require(None not in row and all(isinstance(x, str) and "\x00" not in x for x in row.values()))
            yield row


def validate_row(r):
    for col in ("conversation_id", "message_id", "msg_index", "ts", "content_type"):
        identifier(r[col])
    require(r["sender"] in ("我", "豆包") and int(r["ts"]) > 0)
    require(re.fullmatch(r"(?:\d+(?:\|\d+)*)?", r["block_types"]))
    require(bool(r["text"].strip()))


def from_csv(path):
    chats, groups, ids = {}, defaultdict(list), set()
    index = path.with_name("chats.csv")
    if index.exists():
        for item in table(index, CHATS):
            key = identifier(item["conversation_id"])
            require(key not in chats)
            chats[key] = item
    has_index = bool(chats)
    for row in table(path, MESSAGES):
        validate_row(row)
        key = row["conversation_id"]
        pair = key, row["message_id"]
        require(pair not in ids, "消息 ID 重复。")
        ids.add(pair)
        if has_index:
            require(key in chats)
        else:
            chats.setdefault(key, dict(title=row["chat_name"], conversation_id=key, conversation_type="3"))
        row["time"] = clock(row["ts"])
        groups[key].append(row)
    for key, item in chats.items():
        if has_index:
            require(int(item["message_count"]) == len(groups[key]), "输入的消息与会话表数量不一致。")
        item["updated"] = max((int(r["ts"]) for r in groups[key]), default=0)
    # Older exports use ascending update order, including empty conversations.
    order = list(reversed(chats.values())) if has_index else sorted(chats.values(), key=lambda c: -c["updated"])
    return order, lambda c: groups[c["conversation_id"]]


def transcript(chat, rows):
    name = " ".join(chat["title"].splitlines())
    head = f"# {name}\n# conversation_id: {chat['conversation_id']}\n# 消息 {len(rows)} 条\n\n"
    return head + "".join(f"{r['time']} {r['sender']}：" +
                          r["text"].replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\n    ") + "\n"
                          for r in rows)


def stats(chats, scope, source):
    return dict(format=1, source=source, scope=scope, timezone="Asia/Shanghai",
                conversations_exported=len(chats), messages_total=0, empty_conversations=0,
                senders=Counter(), content_types=Counter(), blocks=Counter(),
                visible_user_messages=0, first_time=None, last_time=None)


def count(summary, rows):
    summary["empty_conversations"] += int(not rows)
    summary["messages_total"] += len(rows)
    for row in rows:
        summary["senders"][row["sender"]] += 1
        summary["content_types"][row["content_type"]] += 1
        summary["blocks"].update(filter(None, row["block_types"].split("|")))
        summary["visible_user_messages"] += int(row["sender"] == "我" and visible(row["text"]))
        t = row["time"]
        summary["first_time"] = min(summary["first_time"] or t, t)
        summary["last_time"] = max(summary["last_time"] or t, t)


def write_archive(dest, chats, get_rows, scope, source, list_only):
    require(chats, "没有匹配的会话。请检查账户状态和筛选条件。")
    report = stats(chats, scope, source)
    if list_only:
        report = {k:report[k] for k in ("format", "source", "scope", "timezone", "conversations_exported")}
    else:
        (dest / "chats").mkdir(mode=0o700)
    report["list_only"] = list_only
    with (dest / "chats.csv").open("x", encoding="utf-8-sig", newline="") as cf:
        index = csv.DictWriter(cf, fieldnames=CHATS)
        index.writeheader()
        if not list_only:
            mf = (dest / "messages.csv").open("x", encoding="utf-8-sig", newline="")
            messages = csv.DictWriter(mf, fieldnames=MESSAGES)
            messages.writeheader()
        try:
            for i, chat in enumerate(reversed(chats), 1):
                cid = identifier(chat["conversation_id"])
                record = dict(idx=i, title=chat["title"], conversation_id=cid,
                              conversation_type=identifier(chat["conversation_type"]))
                if not list_only:
                    rows = sorted(get_rows(chat), key=lambda r: (int(r["msg_index"]), int(r["message_id"])))
                    for row in rows:
                        validate_row(row)
                        require(row["conversation_id"] == cid)
                        row["chat_name"] = chat["title"]
                        messages.writerow(row)
                    name = f"chats/{i:05d}_{cid}.txt"
                    (dest / name).write_bytes(transcript(chat, rows).encode("utf8"))
                    record.update(file=name, message_count=len(rows),
                                  first_time=rows[0]["time"] if rows else "", last_time=rows[-1]["time"] if rows else "")
                    count(report, rows)
                index.writerow(record)
                if i % 100 == 0:
                    print(f"已处理 {i}/{len(chats)} 个会话", flush=True)
        finally:
            if not list_only:
                mf.close()
    if not list_only:
        report["messages_sha256"] = digest(dest / "messages.csv")
    report["chats_sha256"] = digest(dest / "chats.csv")
    (dest / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return verify(dest)


def digest(path):
    h = hashlib.sha256()
    with regular(path).open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def verify(dest):
    report = json.loads(regular(dest / "summary.json").read_bytes())
    require(report["format"] == 1 and report["chats_sha256"] == digest(dest / "chats.csv"))
    chats = list(table(dest / "chats.csv", CHATS))
    require(bool(chats) and len(chats) == report["conversations_exported"] == len({c["conversation_id"] for c in chats}))
    require(report["scope"] in ("all", "selected", "recent") and report["source"] in ("desktop","csv"))
    if report["list_only"]:
        require(not (dest / "messages.csv").exists() and not (dest / "chats").exists())
        return report
    require(digest(dest / "messages.csv") == report["messages_sha256"], "消息文件校验失败。")
    groups = defaultdict(list)
    seen = set()
    for r in table(dest / "messages.csv", MESSAGES):
        validate_row(r)
        cid = r["conversation_id"]
        key = cid, r["message_id"]
        require(key not in seen and clock(r["ts"]) == r["time"])
        seen.add(key)
        groups[cid].append(r)
    check = stats(chats, report["scope"], report["source"])
    for i, chat in enumerate(chats, 1):
        cid = identifier(chat["conversation_id"])
        rows = groups.pop(cid, [])
        require(chat["file"] == f"chats/{i:05d}_{cid}.txt" and int(chat["idx"]) == i)
        require(len(rows) == int(chat["message_count"]))
        require(all(r["chat_name"] == chat["title"] for r in rows))
        require(chat["first_time"] == (rows[0]["time"] if rows else "") and
                chat["last_time"] == (rows[-1]["time"] if rows else ""))
        require(all(int(a["msg_index"]) <= int(b["msg_index"]) for a,b in zip(rows,rows[1:])))
        require(regular(dest / chat["file"]).read_bytes() == transcript(chat, rows).encode(), "会话文本校验失败。")
        count(check, rows)
    require(not groups and len(list((dest / "chats").glob("*.txt"))) == len(chats))
    require(all(report[k] == v for k,v in check.items()), "汇总和逐条统计不一致。")
    return report


def select(chats, args):
    if args.conv:
        wanted = {identifier(i.strip()) for i in args.conv.split(",")}
        result = [c for c in chats if c["conversation_id"] in wanted]
        require(len(result) == len(wanted), "指定的会话没有全部找到。")
        return result, "selected"
    if args.limit:
        return chats[:args.limit], "recent"
    return chats, "all"


def destination(path):
    if not path:
        base = Path.home() / ".local/share/ai-yearbook/doubao"
        path = base / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = path.expanduser()
    require(not path.is_symlink())
    path = path.resolve()
    require(not path.exists() and not path.is_relative_to(ROOT.parent)
            and not any((parent / ".git").exists() for parent in path.parents),
            "请使用仓库和技能目录外、尚不存在的新目录。")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def export(args):
    out = destination(args.out)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".doubao-") as workspace:
        stage = Path(workspace) / "archive"
        stage.mkdir(mode=0o700)
        if args.desktop:
            from doubao_desktop import desktop
            with desktop(args.restart) as source:
                chats, scope = select(source.conversations(args.limit), args)
                result = write_archive(stage, chats, source.messages, scope, "desktop", args.list)
        else:
            path = args.from_csv.expanduser().absolute()
            previous = None
            if path.name == "messages.csv" and path.with_name("summary.json").is_file():
                if json.loads(regular(path.with_name("summary.json")).read_bytes()).get("format") == 1:
                    previous = verify(path.parent)
            items, read = from_csv(path)
            chats, scope = select(items, args)
            if scope == "all" and previous:
                scope = previous["scope"]
            result = write_archive(stage, chats, read, scope, "csv", args.list)
        require(not out.exists() and not out.is_symlink())
        stage.rename(out)
    print(out)
    return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--desktop", action="store_true", help="从本人的 Mac 豆包桌面端只读导出")
    action.add_argument("--from-csv", type=Path, help="从已有十列 messages.csv 离线重建")
    action.add_argument("--verify", type=Path, help="检查本工具生成的导出目录")
    parser.add_argument("--restart", action="store_true", help="已获准临时重启运行中的桌面端")
    parser.add_argument("--out", type=Path, help="全新私有本地目录")
    parser.add_argument("--list", action="store_true", help="仅导出目录")
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--limit", type=int, help="最近 N 个会话")
    subset.add_argument("--conv", help="指定会话编号，多个用逗号分隔")
    args = parser.parse_args()
    if ((args.limit is not None and args.limit < 1) or (args.restart and not args.desktop)
            or (args.verify and (args.limit or args.conv or args.list or args.out)) or args.conv == ""):
        parser.error("参数组合无效。")
    if args.verify:
        result = verify(args.verify.expanduser().absolute())
    else:
        result = export(args)
    print("校验通过，合计", result["conversations_exported"], "个会话。")
    if not result["list_only"]:
        print("消息", result["messages_total"], "空会话", result["empty_conversations"],
              "本人可见文字", result["visible_user_messages"])


if __name__ == "__main__":
    sys.modules["doubao_export"] = sys.modules[__name__]
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        main()
    except Invalid as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt:
        raise SystemExit("已中止。") from None
    except Exception as exc:
        raise SystemExit(f"导出或校验未完成（{type(exc).__name__}）。请检查本机权限和输入格式。") from None
