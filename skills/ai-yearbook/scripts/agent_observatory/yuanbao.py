"""Read explicit Yuanbao conversation exports only. No application storage or attachments."""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from .adapters import digest, stamp
from .collect import event, safe

MAX_FILE = 32 * 1024 * 1024
MAX_ARCHIVE = 256 * 1024 * 1024


def unwrap(doc):
    for _ in range(4):
        if not isinstance(doc, dict):
            break
        if isinstance(doc.get("convs"), list):
            return doc
        metadata = doc.get("metadata") or {}
        if isinstance(doc.get("messages"), list) and isinstance(metadata, dict) and (
                doc.get("platform") == "yuanbao" or metadata.get("platform") == "yuanbao"):
            return doc
        doc = next((doc[k] for k in ("data", "result", "response", "payload")
                    if isinstance(doc.get(k), dict)), None)
    raise ValueError("unknown Yuanbao document")


def human_text(turn, normalized):
    if normalized:
        value = turn.get("content")
        return value.get("text") if isinstance(value, dict) else value
    parts = []
    for speech in turn.get("speechesV2") or []:
        for block in speech.get("content") or []:
            if block.get("type") == "text" and isinstance(block.get("msg"), str) and block["msg"].strip():
                parts.append(block["msg"])
    return "\n".join(parts) or turn.get("displayPrompt")


def parse(doc, expected=None):
    """Convert one detail response. Reject unrelated documents and mismatched browser tabs."""
    doc = unwrap(doc)
    normalized = "convs" not in doc
    turns = doc["messages" if normalized else "convs"]
    cid = doc.get("conversationId") or doc.get("sessionId") or doc.get("id")
    if expected and cid and str(cid) != expected:
        raise ValueError("conversation mismatch")
    cid = cid or expected
    if not cid:
        # Some raw single-chat files omit the conversation ID. Do not use file names or titles.
        cid = digest([(t.get("index"), t.get("createTime")) for t in turns if isinstance(t, dict)])
    if not isinstance(cid, (str, int)) or isinstance(cid, bool):
        raise ValueError("invalid conversation")
    rows = []
    errors = int(bool(doc.get("hasMore") or doc.get("hasMoreBefore")))
    skipped = 0
    for turn in turns:
        if not isinstance(turn, dict):
            errors += 1
            continue
        role = turn.get("role" if normalized else "speaker")
        if role not in ("user", "human"):
            errors += int(role not in ("ai", "assistant", "system", "bot", "tool"))
            continue
        try:
            text = human_text(turn, normalized)
        except (AttributeError, TypeError):
            errors += 1
            continue
        if (not isinstance(text, str) or not text.strip()
                or text.strip() in ("[图片]", "[文件]", "[附件]", "[语音]", "[视频]")):
            skipped += 1
            continue
        raw = turn.get("timestamp" if normalized else "createTime")
        ts = stamp(raw) if isinstance(raw, (int, float, str)) and not isinstance(raw, bool) else None
        if not ts or not "2000" <= ts[:4] <= "2100":
            errors += 1
            continue
        mid = turn.get("messageId") or turn.get("id") or (turn.get("index"), ts, text)
        row = event("yuanbao", "user", text, timestamp=ts, conversation_id="yuanbao:" + str(cid),
                    message_id=digest("yuanbao", str(cid), mid),
                    metadata={"source_format": "yuanbao_export"})
        if row:
            rows.append(row)
    return rows, {"files": 1, "read_errors": errors, "skipped_nontext": skipped}


def documents(path):
    if path.suffix.lower() == ".json":
        if path.stat().st_size > MAX_FILE:
            raise ValueError
        yield path.read_bytes()
    elif path.suffix.lower() == ".zip":
        # Read only JSON members in memory. No archive paths are extracted.
        with ZipFile(path) as z:
            members = []
            for item in z.infolist():
                name = PurePosixPath(item.filename.replace("\\", "/"))
                if (item.is_dir() or name.suffix.lower() != ".json" or name.is_absolute()
                        or name.name in ("manifest.json", "index.json")
                        or any(s.startswith(".") or s.lower() in ("attachments", "assets", "__macosx",
                            "cookies", "tokens", "credentials") for s in name.parts)
                        or name.stem.lower() in ("auth", "credentials", "tokens", "cookies", "secrets")):
                    continue
                members.append(item)
            if (not members or any(m.file_size > MAX_FILE for m in members)
                    or sum(m.file_size for m in members) > MAX_ARCHIVE):
                raise ValueError
            for item in members:
                yield z.read(item)
    else:
        raise ValueError


def collect_yuanbao(home, path=None):
    path = path or home / ".local/share/ai-yearbook/yuanbao"
    records, meta = [], {"files": 0, "read_errors": 0, "skipped_nontext": 0}
    if not safe(path) or not path.exists():
        return records, meta
    files = (sorted(p for p in path.iterdir() if p.suffix.lower() in (".json", ".zip")
                    and not p.name.startswith(".")) if path.is_dir() else [path])
    for f in files:
        if not safe(f) or not f.is_file():
            meta["read_errors"] += 1
            continue
        try:
            for raw in documents(f):
                try:
                    batch, stats = parse(json.loads(raw.decode("utf-8-sig")))
                except (ValueError, RecursionError, OverflowError, TypeError):
                    meta["read_errors"] += 1
                    continue
                records.extend(batch)
                for key, value in stats.items():
                    meta[key] += value
        except (BadZipFile, OSError, EOFError, RuntimeError, ValueError):
            meta["read_errors"] += 1
    return records, meta
