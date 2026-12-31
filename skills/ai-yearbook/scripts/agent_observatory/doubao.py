"""Read the user's local Doubao desktop export placed in the import directory.

Only the exported visible text table is read. Never open the app profile,
cookies, attachments or the export's raw JSON blocks.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from .adapters import digest
from .collect import safe, event, iso_from_ms

ROLES = {"我": "user", "豆包": "assistant"}
REQUIRED = ("conversation_id", "message_id", "sender", "ts", "text")
PLACEHOLDER = re.compile(
    r"\[(?:图片|视频|音乐|文件|卡片|内容卡片|附件\d*|生成图片(?: \d+ 张)?|生成内容|生成视频|阅读链接|过程信息|空消息|块\d+|豆包新春红包|nvt)\]"
)


def import_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".local/share/agent-interaction-observatory/raw/doubao"


def visible(text: str) -> bool:
    """Drop attachment, card and process placeholders that carry no spoken text."""
    return bool(PLACEHOLDER.sub("", text).strip())


def collect_doubao(home: Path | None = None, path: Path | None = None) -> tuple[list[dict], dict]:
    path = path or import_dir(home) / "messages.csv"
    if not safe(path) or not path.is_file():
        return [], {"files": 0, "status": "unavailable",
                    "reason": "No exported messages.csv in raw/doubao"}
    rows: list[dict] = []
    conversations: set[str] = set()
    skipped = errors = 0
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            csv.field_size_limit(16 * 1024 * 1024)
            reader = csv.DictReader(handle)
            if not reader.fieldnames or not set(REQUIRED) <= set(reader.fieldnames):
                raise ValueError("Unexpected messages.csv header")
            for entry in reader:
                sender = (entry.get("sender") or "").strip()
                role = ROLES.get(sender)
                cid = (entry.get("conversation_id") or "").strip()
                mid = (entry.get("message_id") or "").strip()
                try:
                    timestamp = iso_from_ms(int((entry.get("ts") or "").strip()) * 1000)
                except (TypeError, ValueError, OverflowError, OSError):
                    timestamp = None
                if role is None or not cid or not mid or not timestamp:
                    errors += 1
                    continue
                if role != "user":
                    continue
                text = entry.get("text") or ""
                if not visible(text):
                    skipped += 1
                    continue
                idx = (entry.get("msg_index") or "").strip()
                row = event(
                    "doubao", role, text, timestamp=timestamp,
                    conversation_id="doubao:" + cid,
                    message_id=digest("doubao", cid, mid),
                    metadata={"source_format": "doubao_export", "file": "messages.csv",
                              "msg_index": int(idx) if idx.isdigit() else None},
                )
                if row is None:
                    skipped += 1
                    continue
                rows.append(row)
                conversations.add(cid)
    except (OSError, UnicodeError, csv.Error, ValueError):
        return [], {"files": 1, "status": "unavailable", "read_errors": 1,
                    "reason": "messages.csv could not be decoded"}
    info = {"files": 1, "status": "parsed" if rows else "unavailable",
            "conversations": len(conversations), "skipped_placeholders": skipped}
    if errors:
        info["read_errors"] = errors
    return rows, info
