import re, hashlib, json


def exclude_local_sessions(rows, home):
    """Drop explicitly private conversations before scanning or persisting any rows."""
    LOCAL_SESSIONS = home / ".local/share/agent-interaction-observatory/local-only-sessions.json"
    if LOCAL_SESSIONS.resolve() != LOCAL_SESSIONS:
        raise ValueError("unexpected_local_sessions_link")
    try:
        blocked = json.loads(LOCAL_SESSIONS.read_bytes())
    except FileNotFoundError:
        return
    if not isinstance(blocked, list) or not all(
            isinstance(item, str) and re.fullmatch("[a-f0-9]{64}", item) for item in blocked):
        raise ValueError("invalid_local_sessions")
    blocked = set(blocked)

    def local_only(row):
        identifier = f"{row.get('source')}\0{row.get('conversation_id')}"
        return hashlib.sha256(identifier.encode()).hexdigest() in blocked

    rows[:] = [r for r in rows if not local_only(r)]
