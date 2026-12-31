from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

failures = Counter()


def safe(path):
    banned = {"tool-results", "attachments", "subagents", "credentials", "cookies"}
    return (path.resolve() == path.absolute()
            and not any(v.lower() in banned for v in path.parts)
            and path.stem.lower() not in {"credentials", "tokens", "cookies", "secrets", "auth"})


SECRET_PATTERNS = [
    (re.compile(r"(?i)(?<![a-z0-9])sk-[A-Za-z0-9_-]{6,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?(?:-----END [^-\n]*PRIVATE KEY-----|\Z)",re.S), "[REDACTED]"),
    (re.compile(r"(?i)(://)[^/\s@:]+:[^/\s@]+@"), r"\1[REDACTED]@"),
    (re.compile(r"(?i)(?:github_pat_|glpat-|hf_|xox[baprs]-|AIza|LTAI|AKIA|AKID|ASIA|npm_)[a-z0-9_-]{16,}|eyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{5,}"), "[REDACTED]"),
    (re.compile(r"(?i)\b(?:set-cookie|cookie|cookies)[\x22' \x60]*[:=][^\r\n]+"), "[REDACTED]"),
    (re.compile(r"(?i)(?:password|passwd|api[_ -]?key|token|authorization|access[_ -]?key(?:id|secret)?|secret|signature|sessionid|密钥|密码|令牌|口令)[\x22'\x60 \t]{0,5}[:=：][\x22'\x60 \t\\]*(?:(?:bearer|basic)\s+)?[^\s,;&\x22'\x60]+"), "[REDACTED]"),
    (re.compile(r"[a-zA-Z0-9+/_-]{300,}={0,2}"), "[REDACTED]"),
    (re.compile(r"(?i)(gh[pousr]_[A-Za-z0-9_]{20,})"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._-]{16,}"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(password|passwd|secret)\s*[=:]\s*[^\s,;]+"), r"\1=[REDACTED]"),
]
HOME_PATH = re.compile(r"/Users/[^/\s]+")
SYSTEM_BLOCK = re.compile(r"<system-reminder[^>]*>.*?</system-reminder>", re.S | re.I)
ENV_BLOCK = re.compile(r"<environment_context>.*?</environment_context>", re.S | re.I)
SKILL_BLOCK = re.compile(r"<skill>.*?</skill>", re.S | re.I)
INTERNAL_BLOCK = re.compile(r"<codex_internal_context[^>]*>.*?</codex_internal_context>", re.S | re.I)
PLUGIN_BLOCK = re.compile(r"<recommended_plugins>.*?</recommended_plugins>", re.S | re.I)
INSTRUCTION_BLOCK = re.compile(r"<INSTRUCTIONS>.*?</INSTRUCTIONS>", re.S | re.I)


def iso_from_ms(value: Any) -> str | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number > 10_000_000_000:
        number /= 1000
    return datetime.fromtimestamp(number, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.replace("\x00", "")
    text = SYSTEM_BLOCK.sub("", text)
    text = ENV_BLOCK.sub("", text)
    text = SKILL_BLOCK.sub("", text)
    text = INTERNAL_BLOCK.sub("", text)
    text = PLUGIN_BLOCK.sub("", text)
    text = INSTRUCTION_BLOCK.sub("", text)
    text = re.sub(r"</?user_query>", "", text, flags=re.I)
    text = re.sub(r"^# AGENTS\.md instructions[^\n]*\n?", "", text.strip(), flags=re.M)
    text = re.sub(r"<user-context>.*?</user-context>", "", text, flags=re.S | re.I)
    text = HOME_PATH.sub("~", text)
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text.strip()


def text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return clean_text(content)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") in {"text", "input_text", "output_text"}:
                    parts.append(str(item.get("text", "")))
        return clean_text("\n".join(parts))
    return ""


def normalize_timestamp(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (ValueError, AttributeError, OverflowError):
        return None


def event(source: str, role: str, text: str, *, timestamp: str | None, conversation_id: str,
          model: str | None = None, project: str | None = None, message_id: str | None = None,
          metadata: dict[str, Any] | None = None, machine: str | None = None) -> dict[str, Any] | None:
    if role != "user" or not timestamp:
        return None
    text = clean_text(text)
    if not text:
        return None
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    stable_id = message_id or hashlib.sha256(f"{source}|{conversation_id}|{role}|{timestamp}|{digest}".encode()).hexdigest()[:24]
    return {
        "message_id": stable_id,
        "conversation_id": conversation_id,
        "timestamp": normalize_timestamp(timestamp),
        "source": source,
        "machine_id": "local",
        "role": role,
        "content": text,
        "content_hash": digest,
        "model": model,
        "project": clean_text(project or "") or None,
        "metadata": metadata or {},
    }


def _json_lines(path: Path) -> Iterable[str]:
    if not safe(path) or not path.is_file() or path.suffix not in (".jsonl", ".zst", ".zstd"):
        failures["ignored"] += 1
        return
    if path.suffix in {".zst", ".zstd"}:
        zstd = shutil.which("zstd")
        if not zstd:
            failures["missing_zstd"] += 1
            return
        try:
            process = subprocess.Popen(
                [zstd, "-dc", str(path)],
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as exc:
            raise RuntimeError("compressed_history_open_failed") from exc
        assert process.stdout is not None
        try:
            yield from process.stdout
        finally:
            process.stdout.close()
            status = process.wait()
        if status:
            raise RuntimeError("compressed_history_read_failed")
        return
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            yield from handle
    except OSError:
        failures["unreadable"] += 1
        return


def read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    try:
        for line in _json_lines(path):
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                failures["malformed"] += 1
                continue
            if isinstance(item, dict) and "\ufffd" not in line:
                yield item
            else:
                failures["invalid"] += 1
    except (OSError, subprocess.SubprocessError):
        return


def collect_codex(HOME) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    root_paths = [HOME / ".codex" / "sessions", HOME / ".codex" / "archived_sessions"]
    records: list[dict[str, Any]] = []
    files = 0
    compressed_files = 0
    originators: Counter[str] = Counter()
    for root in root_paths:
        if not safe(root):
            continue
        for path in root.glob("**/rollout-*.jsonl*"):
            if "subagents" in path.parts:
                continue
            files += 1
            compressed_files += int(path.suffix == ".zst")
            session_id: str | None = None
            originator: str | None = None
            for item in read_jsonl(path):
                if item.get("type") == "session_meta":
                    payload = item.get("payload", {})
                    if isinstance(payload, dict):
                        session_id = payload.get("session_id") or payload.get("id") or session_id
                        originator = payload.get("originator") or originator
                    continue
                payload = item.get("payload", {})
                if not isinstance(payload, dict) or item.get("type") != "response_item" or payload.get("type") != "message":
                    continue
                role = payload.get("role")
                if role != "user":
                    continue
                text = text_from_content(payload.get("content"))
                record = event("codex", role, text, timestamp=item.get("timestamp"),
                               conversation_id=session_id or path.stem,
                               project=None, message_id=payload.get("id"),
                               metadata={"file": path.name, "subagent": "subagents" in path.parts,
                                         "compressed": path.suffix == ".zst",
                                         "originator": originator})
                if record:
                    records.append(record)
            originators[originator or "unknown"] += 1
    return records, {"files": files, "compressed_files": compressed_files, "originators": dict(originators), "status": "parsed"}


def collect_workbuddy(HOME) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    root = HOME / ".workbuddy" / "projects"
    records: list[dict[str, Any]] = []
    files = 0
    if not safe(root):
        return [], {"files": 0, "status": "unavailable"}
    for path in root.glob("**/*.jsonl"):
        if "tool-results" in path.parts:
            continue
        files += 1
        for item in read_jsonl(path):
            if item.get("type") != "message" or item.get("role") != "user":
                continue
            text = text_from_content(item.get("content"))
            # WorkBuddy injects a large workspace context into user turns. Keep the actual prompt.
            text = re.sub(r"<system-reminder[^>]*>.*?</system-reminder>", "", text, flags=re.S | re.I).strip()
            record = event("workbuddy", item["role"], text, timestamp=iso_from_ms(item.get("timestamp")),
                           conversation_id=item.get("sessionId") or path.stem,
                           model=None, project=path.parent.parent.name, message_id=item.get("id"),
                           metadata={"file": path.name, "subagent": "subagents" in path.parts})
            if record:
                records.append(record)
    return records, {"files": files, "status": "parsed"}
