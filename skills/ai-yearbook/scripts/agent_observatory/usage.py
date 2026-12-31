"""Beijing-time history of personal prompts. Never export text, IDs or paths."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

BEIJING = timezone(timedelta(hours=8))
DAY_START = 6


def _injected(source: str, text: str) -> bool:
    # These older clients sometimes serialize a scheduler request as a user turn.
    body = text.casefold()
    if body.startswith("automation:") and "automation id:" in body:
        return True
    if source in {"qclaw", "openclaw"}:
        return body.startswith(("read heartbeat.md", "system:", "[cron:"))
    return source == "opencode" and bool(re.match(r'^\{\s*"_meta"\s*:', body)) and "mavis" in body[:180]


def personal_prompts(rows, skipped):
    from .stats import automation_conversations, real_user_texts

    auto = automation_conversations(rows)
    human = [r for r in rows if r.get("conversation_id", "") not in auto]
    for r, text in real_user_texts(human):
        meta = r.get("metadata") or {}
        source = r.get("source") or "unknown"
        if meta.get("subagent") or _injected(source, text):
            skipped["background"] += 1
            continue
        if meta.get("timestamp_source"):
            skipped["estimated"] += 1
            continue
        try:
            dt = datetime.fromisoformat((r.get("timestamp") or "").replace("Z", "+00:00"))
            if dt.tzinfo is None:
                raise ValueError
            dt = dt.astimezone(BEIJING)
        except (AttributeError, TypeError, ValueError, OverflowError):
            skipped["invalid"] += 1
            continue
        yield dt, source, r, text
