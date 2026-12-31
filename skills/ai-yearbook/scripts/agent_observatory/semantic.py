"""Prepare time-ordered, in-session context for offline emotion review."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re

from .usage import BEIJING


@dataclass(frozen=True)
class Turn:
    at: datetime
    source: str
    row: dict
    text: str
    prior: str
    reply: str
    key: str


def _clip(s, limit):
    if len(s) <= limit:
        return s
    return s[:limit//2] + " … " + s[-limit//2:]


def reply_excerpt(content):
    """Clip at ingestion so the local service need not retain whole assistant replies."""
    return _clip(content, 180) if isinstance(content, str) else ""


def turns(rows):
    from .frustration import distinct_prompts

    prompts = list(distinct_prompts(rows))
    eligible = {id(row): (dt, text) for dt, _, row, text in prompts}
    sessions = defaultdict(list)
    for index, row in enumerate(rows):
        cid = row.get("conversation_id")
        if not cid:
            continue
        group = row.get("machine_id"), row.get("source"), cid
        if id(row) in eligible:
            dt, text = eligible[id(row)]
            sessions[group].append((dt, index, id(row), text))
        elif row.get("role") == "assistant" and row.get("content"):
            meta = row.get("metadata") or {}
            if meta.get("subagent") or meta.get("timestamp_source"):
                continue
            try:
                dt = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    continue
                dt = dt.astimezone(BEIJING)
            except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
                continue
            sessions[group].append((dt, index, None, row["content"]))

    contexts = {}
    for session in sessions.values():
        prior = reply = ""
        last_user = last_reply = None
        for dt, _, ident, text in sorted(session):
            if ident is None:
                reply, last_reply = text, dt
                continue
            # Never treat simultaneous replays as a preceding user turn.
            contexts[ident] = (
                _clip(prior, 110) if last_user and last_user < dt <= last_user + timedelta(hours=6) else "",
                reply_excerpt(reply) if last_reply and dt <= last_reply + timedelta(hours=6) else "",
            )
            prior, last_user, reply, last_reply = text, dt, "", None

    for dt, source, row, text in prompts:
        prior, reply = contexts.get(id(row), ("", ""))
        payload = [dt.isoformat(), source, row.get("machine_id"), row.get("conversation_id"),
                   text, prior, reply]
        key = sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:24]
        yield Turn(dt, source, row, text, prior, reply, key)


def segments(text, size=1450, overlap=130):
    """Cover every character of a long prompt, including text across chunk boundaries."""
    if not 0 <= overlap < size:
        raise ValueError("invalid_overlap")
    start = 0
    while start < len(text):
        yield start, text[start:start + size]
        if start + size >= len(text):
            break
        start += size - overlap


# Evidence is portable without adding another copy of any message. Store indices
# into the already-sanitized text and return a short phrase only to the local UI.
REASONS = frozenset(("理解偏差", "擅自改动", "未按要求", "反复出错", "视觉与交互",
                     "技术方案", "评估方法", "缺少依据", "执行进度", "响应速度",
                     "工具与环境", "交付质量", "原因未明"))
LEVELS = ("", "表达不满", "强烈责备", "直接辱骂或粗口")
REVIEW = "reviews/frustration.json"


class Review(dict):
    """Coverage includes neutral judgments. Optional provenance is backward compatible."""

    def __init__(self, coverage=(), automatic=(), uncertain=()):
        super().__init__(dict.fromkeys(coverage))
        self.automatic = frozenset(automatic)
        self.uncertain = frozenset(uncertain)
        if (len(self.automatic) != len(automatic) or len(self.uncertain) != len(uncertain)
                or not self.uncertain <= self.automatic <= self.keys()):
            raise ValueError("invalid_review_provenance")


def load_review(path):
    if not path.is_file():
        return {}
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("unexpected_review_link")
    obj = json.loads(path.read_bytes())
    if not isinstance(obj, dict) or obj.get("format") != 1:
        raise ValueError("unsupported_review")
    coverage = obj.get("coverage")
    if (not isinstance(coverage, list) or not isinstance(obj.get("positive"), dict)
            or not all(isinstance(k, str) and re.fullmatch(r"[a-f0-9]{24}", k) for k in coverage)):
        raise ValueError("invalid_review_keys")
    automatic, uncertain = obj.get("automatic", []), obj.get("uncertain", [])
    if not all(isinstance(field, list) and all(isinstance(k, str) for k in field)
               for field in (automatic, uncertain)):
        raise ValueError("invalid_review_provenance")
    reviewed = Review(coverage, automatic, uncertain)
    if len(reviewed) != len(coverage):
        raise ValueError("duplicate_review_key")
    audit = obj.get("audit", {})
    if not isinstance(audit, dict) or any(
            field in audit and (type(audit[field]) is not int or audit[field] != len(keys))
            for field, keys in (("prompts", coverage), ("automatic", automatic), ("uncertain", uncertain))):
        raise ValueError("review_count_mismatch")
    for key, value in obj["positive"].items():
        if key not in reviewed or key in reviewed.uncertain or not isinstance(value, list):
            raise ValueError("invalid_review_decision")
        reviewed[key] = _checked(value)
    return reviewed


def _checked(value):
    if len(value) != 4:
        raise ValueError("invalid_review_decision")
    level, reason, start, length = value
    if (type(level) is not int or level not in (1, 2, 3)
            or not isinstance(reason, str) or reason not in REASONS
            or type(start) is not int or start < 0
            or type(length) is not int or not 1 <= length <= 16):
        raise ValueError("invalid_review_decision")
    return level, reason, start, length


def decision(turn, value):
    if value is None:
        return None
    level, reason, start, length = _checked(value)
    span = turn.text[start:start+length]
    if (len(span) != length or not re.fullmatch(r"[\u3400-\u9fff，！？、 ]+", span)
            or not re.search(r"[\u3400-\u9fff]", span)):
        raise ValueError("invalid_review_span")
    return level, LEVELS[level], reason, span
