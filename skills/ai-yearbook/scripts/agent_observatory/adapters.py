"""Read-only adapters. Never open a browser store, attachment or credential file."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from .collect import safe, event, iso_from_ms, normalize_timestamp, read_jsonl, text_from_content


def digest(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:24]


def stamp(value):
    if isinstance(value, str) and not value.isdigit():
        try:
            result = normalize_timestamp(value)
            return result if result and result.endswith("Z") else None
        except (TypeError, ValueError, OSError):
            return None
    try:
        return iso_from_ms(value) if value else None
    except (OverflowError, ValueError, OSError):
        return None


def readonly(path):
    if not safe(path):
        raise ValueError("unsafe database link")
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=3))


WRAPPERS = re.compile(
    r"<(notification|system|system_notification|task-notification|local-command-stdout|"
    r"timestamp|agent_skills|git-context|uploaded_files|attached_files|manually_attached_skills|"
    r"agent_transcripts|image_files|terminal_selection|code_selection)\b[^>]*>.*?</\1>",
    re.S | re.I,
)


def item(source, path, session, role, content, time, index, **metadata):
    if role != "user":
        return None
    text = text_from_content(content)
    if role == "user":
        text = WRAPPERS.sub("", text).strip()
    if not text or text == "[REDACTED]":
        return None
    ts = stamp(time)
    if not ts:
        ts = iso_from_ms(path.stat().st_mtime)
        metadata["timestamp_source"] = "file_mtime"
    return event(source, role, text, timestamp=ts, conversation_id=source + ":" + session,
                 message_id=digest(source, session, index, role, text), metadata=metadata)


def result(rows, files, **fields):
    return rows, {"files": files, "status": "parsed" if rows else "unavailable", **fields}


def exclude_deleted(root, collected):
    rows, info = collected
    path = root / "workbuddy.db"
    if path.is_file():
        with readonly(path) as db:
            columns = {x[1] for x in db.execute("pragma table_info(sessions)")}
            if {"id", "deleted_at"} <= columns:
                deleted = {x[0] for x in db.execute("select id from sessions where deleted_at is not null")}
                kept = [r for r in rows if r["conversation_id"] not in deleted]
                info["excluded_deleted_messages"] = len(rows) - len(kept)
                rows = kept
    return rows, info


def claude(root, name):
    rows, seen = [], Counter()
    files = sorted((root / "projects").rglob("*.jsonl"))
    for f in files:
        if "tool-results" in f.parts or "subagents" in f.parts:
            continue
        for i, obj in enumerate(read_jsonl(f)):
            role, msg = obj.get("type"), obj.get("message")
            if role != "user" or obj.get("isMeta"):
                continue
            sid = obj.get("sessionId") or f.stem
            sub = "subagents" in f.parts
            row = item(name, f, sid + ("/" + f.stem if sub else ""), role,
                       msg.get("content") if isinstance(msg, dict) else msg, obj.get("timestamp"),
                       obj.get("uuid") or (f.stem, i), subagent=sub)
            if row:
                row["project"] = text_from_content(obj.get("cwd")) or None
                if isinstance(msg, dict):
                    row["model"] = text_from_content(msg.get("model")) or None
                rows.append(row)
                if role == "user" and not sub:
                    seen[sid, row["content_hash"]] += 1
    history = root / "history.jsonl"
    added = 0
    if history.is_file():
        for i, obj in enumerate(read_jsonl(history)):
            sid = obj.get("sessionId") or "history"
            row = item(name, history, sid, "user", obj.get("display"), obj.get("timestamp"),
                       ("history", i), history=True)
            if not row:
                continue
            key = sid, row["content_hash"]
            if seen[key]:
                seen[key] -= 1
                continue
            row["project"] = text_from_content(obj.get("project")) or None
            rows.append(row)
            added += 1
    extra = {}
    if "status" not in extra and added and added == len(rows):
        extra["status"] = "history_only"
    return result(rows, len(files) + int(history.is_file()), history_records=added, **extra)


def normalized(text):
    return re.sub(r"\s+", "", text)


def kimi(home):
    """Merge by native session and occurrence, keeping the most precise timestamp."""
    groups = {name: [] for name in ("kimi", "kimi-code")}
    files, skipped = Counter(), Counter()
    known = defaultdict(Counter)
    session_project = {}
    old = home / ".kimi/sessions"
    new = home / ".kimi-code/sessions"

    def merge(name, sid, batch):
        # Match a multiset from prior mirrors, never collapse repeats in one stream.
        seen = known[sid].copy()
        for row in batch:
            if not row:
                continue
            key = row["role"], normalized(row["content"])
            if seen[key]:
                seen[key] -= 1
                skipped[name] += 1
                continue
            groups[name].append(row)
            known[sid][key] += 1

    def legacy_session(path):
        if path.parent.parent.name == "subagents":
            return path.parents[2].name + "/" + path.parent.name
        return path.parent.name

    for f in sorted(old.rglob("wire.jsonl")):
        files["kimi"] += 1
        sid = legacy_session(f)
        session_project[sid] = f.parent.parent.name
        batch = []
        for i, obj in enumerate(read_jsonl(f)):
            msg = obj.get("message") or {}
            payload = msg.get("payload") or {}
            if msg.get("type") == "TurnBegin":
                role, content = "user", payload.get("user_input")
            elif msg.get("type") == "ContentPart" and payload.get("type") == "text":
                role, content = "assistant", payload.get("text")
            else:
                continue
            batch.append(item("kimi", f, sid, role, content, obj.get("timestamp"),
                              ("wire", i), subagent="/" in sid))
        merge("kimi", sid, batch)

    for f in sorted(new.rglob("wire.jsonl")):
        files["kimi-code"] += 1
        parent = f.parents[2] if f.parent.parent.name == "agents" else f.parent
        sid = re.sub(r"^(?:ses|sid|session)_", "", parent.name)
        if f.parent.parent.name == "agents" and f.parent.name != "main":
            sid += "/" + f.parent.name
        if "/" in sid:
            continue
        session_project.setdefault(sid, parent.parent.name)
        primary, backup = [], []
        created = last = None
        for i, obj in enumerate(read_jsonl(f)):
            typ = obj.get("type")
            if typ == "metadata":
                created = obj.get("created_at")
            if typ == "turn.prompt":
                if (obj.get("origin") or {}).get("kind") in {"background_task", "skill_activation", "injection"}:
                    continue
                last = obj.get("time")
                primary.append(item("kimi-code", f, sid, "user", obj.get("input"), last,
                                    i, origin=(obj.get("origin") or {}).get("kind")))
            elif typ == "context.append_loop_event":
                ev = obj.get("event") or {}
                part = ev.get("part") or {}
                if ev.get("type") == "content.part" and part.get("type") == "text":
                    primary.append(item("kimi-code", f, sid, "assistant", part.get("text"),
                                        obj.get("time") or last, i))
            elif typ == "context.append_message":
                msg = obj.get("message") or {}
                if (msg.get("origin") or {}).get("kind") in {"background_task","skill_activation","injection"}:
                    continue
                info = {} if obj.get("time") or not created else {"timestamp_source":"session_creation"}
                backup.append(item("kimi-code", f, sid, msg.get("role"), msg.get("content"),
                                   obj.get("time") or created, i, **info))
        merge("kimi-code", sid, primary)
        merge("kimi-code", sid, backup)

    for f in sorted(old.rglob("context*.jsonl")):
        files["kimi"] += 1
        sid = legacy_session(f)
        session_project.setdefault(sid, f.parent.parent.name)
        merge("kimi", sid, (item("kimi", f, sid, obj.get("role"), obj.get("content"),
                                 obj.get("timestamp"), (f.name, i), subagent="/" in sid)
                            for i, obj in enumerate(read_jsonl(f))))

    # History has no session IDs. Match by project and occurrence across the two stores.
    per_project = defaultdict(Counter)
    for sid, counts in known.items():
        for (role, text), n in counts.items():
            if role == "user":
                per_project[session_project[sid]][text] += n
    for name in ("kimi", "kimi-code"):
        for f in sorted((home / ("." + name) / "user-history").glob("*.jsonl")):
            files[name] += 1
            seen = per_project[f.stem].copy()
            for i, obj in enumerate(read_jsonl(f)):
                row = item(name, f, "history-" + f.stem, "user", obj.get("content"),
                           None, i, history=True, conversation_source="history_file")
                if not row:
                    continue
                text = normalized(row["content"])
                if seen[text]:
                    seen[text] -= 1
                    skipped[name] += 1
                else:
                    groups[name].append(row)
                    per_project[f.stem][text] += 1
    return {k: result(v, files[k], mirror_matches=skipped[k]) for k, v in groups.items()}
