"""Synthetic native files. No user home lookup, account details or remote services."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import csv
from hashlib import sha256
import json
import sqlite3
from uuid import UUID

from agent_observatory.usage import BEIJING
from agent_observatory.semantic import turns
from agent_observatory.frustration import review_digest

MARKER = "SYNTHETIC_ONLY_年报样例正文"
PHRASE = "再改一次"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")


def fixtures(home, year):
    """Exercise every native reader, deletion, mirrors, automation, opt-out and year cutoffs."""
    files = defaultdict(list)
    doubao = []
    yuanbao = []
    counts = Counter()
    monthly = [0] * 12
    active = 0
    first = date(year, 1, 1)
    channels = ["doubao", "claude-code", "claude-opus", "kimi", "kimi-code", "workbuddy", "codex"]
    leads = ["doubao"] * 2 + ["kimi-code"] + ["claude-code"] * 2 + ["codex"] * 7
    def codex(sid, stamp, text, mid, role="user", folder="sessions"):
        f = files[f".codex/{folder}/rollout-{sid}.jsonl"]
        if not f:
            f.append(dict(type="session_meta", payload=dict(id=sid)))
        f.append(dict(timestamp=stamp, type="response_item", payload=dict(
            type="message", role=role, content=[dict(type="input_text", text=text)], id=mid)))

    for i in range((date(year, 12, 31) - first).days + 1):
        day = first + timedelta(days=i)
        if i % 19 == 6:
            continue
        active += 1
        m = day.month - 1
        size = 8 + (i * 29) % 21 + 2*m + (m % 4)*3
        for j in range(size):
            source = leads[m] if j % 4 else channels[(i+j) % len(channels)]
            if j == 4 and i % 3 == 0:
                source = "yuanbao"
            if j == 0 and i % 4 == 3:
                source = "workbuddy"
                ts = datetime(year, m+1, day.day, (m*3) % 5, (i*17)%60, tzinfo=BEIJING)
            else:
                ts = datetime(year, m+1, day.day, 8+j%16, (i+j)%60, j, tzinfo=BEIJING)
            stamp = ts.isoformat()
            mid = f"demo-{i}-{j}"
            msg = ["请帮忙梳理", "为什么？", "好的", "重新排版", "必须检查", "提交", "晴天", "请改短点"][j%8]
            if j == 1 and day.day in (3, 11, 19) and day.day <= 5+2*m:
                msg = PHRASE
            text = msg if msg == "好的" else msg + MARKER + mid
            if source == "codex":
                codex("main", stamp, text, mid)
            elif source == "doubao":
                doubao.append(["demo", mid, "我", int(ts.timestamp()), text])
            elif source == "yuanbao":
                yuanbao.append(dict(index=len(yuanbao), speaker="human", createTime=int(ts.timestamp()),
                                    displayPrompt=text))
            elif source.startswith("claude"):
                root = ".claude" if source == "claude-code" else ".claude-opus"
                files[f"{root}/projects/demo/main.jsonl"].append(dict(
                    type="user", sessionId="main", uuid=mid, timestamp=stamp, message=dict(content=text)))
                if j == 2:
                    files[f"{root}/history.jsonl"].append(dict(
                        sessionId="main", display=text, timestamp=int(ts.timestamp()*1000)))
            elif source == "workbuddy":
                files[".workbuddy/projects/demo/session.jsonl"].append(dict(
                    type="message", role="user", sessionId="main-wb", timestamp=int(ts.timestamp()*1000),
                    id=mid, content=text))
            elif source == "kimi":
                files[".kimi/sessions/demo/old/wire.jsonl"].append(dict(
                    timestamp=stamp, message=dict(type="TurnBegin", payload=dict(user_input=text))))
            else:
                files[".kimi-code/sessions/demo/ses_current/agents/main/wire.jsonl"].append(
                    dict(type="turn.prompt", time=stamp, input=text))
            counts[source] += 1
            monthly[m] += 1
    stamp = f"{year}-01-01T08:30:00+08:00"
    codex("excluded", stamp, MARKER, "private")
    codex("main", stamp, MARKER, "reply", "assistant")
    codex("bot", stamp, "<heartbeat> automated", "system")
    codex("main", f"{year-1}-12-30T08:00:00+08:00", MARKER, "outside")
    first_user = files[".codex/sessions/rollout-main.jsonl"][1]
    files[".codex/archived_sessions/rollout-main.jsonl"] = [
        dict(type="session_meta", payload=dict(id="main")), first_user]
    files[".workbuddy/projects/demo/session.jsonl"].append(dict(type="message", role="user", sessionId="trash",
        timestamp=int(ts.timestamp()*1000), id="deleted", content=MARKER))
    for rel, items in files.items():
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf8") as stream:
            for item in items:
                print(json.dumps(item, ensure_ascii=False), file=stream)
    db = sqlite3.connect(home / ".workbuddy/workbuddy.db")
    try:
        db.execute("create table sessions (id text, deleted_at integer)")
        db.execute("insert into sessions values ('trash', 1)")
        db.commit()
    finally:
        db.close()
    app = home / ".local/share/agent-interaction-observatory"
    write(app / "local-only-sessions.json", [sha256(b"codex\0excluded").hexdigest()])
    path = app / "raw/doubao/messages.csv"
    path.parent.mkdir(parents=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(["conversation_id","message_id","sender","ts","text"])
        w.writerows(doubao)
        w.writerow(["demo", "placeholder", "我", int(ts.timestamp()), "[图片]"])
    write(home / ".local/share/ai-yearbook/yuanbao/demo.json",
          dict(conversationId="demo-yuanbao", convs=yuanbao))
    def metric(n):
        return dict(messages=n, chars=8*n, han=6*n)
    write(home / "snapshot.json", dict(through=f"{year}-12-31", months=[
        dict(month=i+1, direct=metric(910-37*i), group=metric(286-9*i), agent=metric(n))
        for i, n in enumerate(monthly)]))
    ledger = [dict(id=str(UUID(int=i+1)), date=f"{year}-{i+1:02}", type="订阅", currency="CNY",
                   cents=3800+((i+1)**2)*70, agent=["Kimi", "Claude Code", "Codex"][i//4])
              for i in range(12)]
    write(home / "ledger.json", ledger)
    return counts, active, sum(r["cents"] for r in ledger)


def review_fixture(home, rows, year):
    """Build a mock published snapshot from the fixture's predetermined labels only."""
    months, positives = defaultdict(Counter), {}
    events, coverage = [], []
    for t in turns(rows):
        if t.at.year != year:
            continue
        months[t.at.strftime("%Y-%m")][t.source] += 1
        coverage.append(t.key)
        if t.text.startswith(PHRASE + MARKER):
            level = 1 + (len(events) % 3)
            positives[t.key] = [level, "未按要求", 0, len(PHRASE)]
            events.append(dict(at=t.at.isoformat(), level=level, key=t.key))
    keys = sorted(positives)
    for e in events:
        e["positions"] = [keys.index(e.pop("key"))]
    index = home / "evidence.json"
    write(index, dict(format=1, coverage=coverage, positive=positives))
    write(home / "review.json", dict(months=months, events=events, review_digest=review_digest(index)))
