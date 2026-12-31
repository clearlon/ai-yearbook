"""Stable names shared by collection, inventory and the dashboard."""
AGENT_SOURCES = (
    "codex", "claude-code", "claude-opus", "kimi-code", "kimi", "workbuddy",
    "cursor", "qclaw", "openclaw", "deepseek-dsh", "trae", "trae-cn", "doubao", "yuanbao",
    "codebuddy", "gemini-cli", "copilot-cli", "opencode", "cline", "roo-code", "kilo-code",
    "chatgpt", "claude-chat", "deepseek-chat", "local-export",
)

# WeChat supplies only monthly comparison totals, never conversation records.
SOURCE_INVENTORY = (*AGENT_SOURCES, "wechat")
