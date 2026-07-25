"""Human-readable MCP failure hints for the agent (and UI)."""

from __future__ import annotations

from typing import Any


def hint_for_error(
    error: str,
    *,
    name: str = "",
    transport: str = "",
    url: str = "",
) -> str:
    """Return actionable setup guidance from a raw MCP error string."""
    err = (error or "").lower()
    name = name or "this server"
    transport = (transport or "").lower()
    url = (url or "").lower()
    tips: list[str] = []

    if any(x in err for x in ("401", "403", "unauthorized", "forbidden", "invalid token", "api key")):
        tips.append(
            f"**Auth required for `{name}`.** "
            "Many Smithery / remote MCP servers need OAuth or an API key beyond "
            "`SMITHERY_API_KEY`. Open Models → MCP → Installed, remove and reinstall, "
            "or add the server’s required env/headers. Tell the user exactly which "
            "credential is missing if the error names it."
        )
    if "oauth" in err or "consent" in err or "login" in err:
        tips.append(
            f"**`{name}` needs interactive OAuth.** The user must complete login in a browser "
            "(Smithery dashboard or the provider’s auth page). KAGE cannot finish that alone."
        )
    if any(x in err for x in ("enotfound", "getaddrinfo", "connection refused", "connecterror", "timed out", "timeout")):
        tips.append(
            f"**`{name}` is unreachable.** Check network, VPN, firewall, and that the "
            "command/URL is correct. For local stdio servers, ensure Node/`npx` is on PATH."
        )
    if "mcp package not installed" in err:
        tips.append("Install the Python package: `pip install mcp` in the kage-api environment.")
    if transport == "stdio" and any(x in err for x in ("not found", "errno 2", "winerror 2", "no such file")):
        tips.append(
            f"**Command for `{name}` not found.** Install the CLI (often Node.js + the npm package) "
            "or fix the command/args in Models → MCP."
        )
    if "smithery" in url or "run.tools" in url:
        tips.append(
            "Smithery remote servers: set `SMITHERY_API_KEY` in `.env`, restart the API, "
            "and complete any per-server OAuth the provider requires (e.g. Gmail)."
        )
    if not tips:
        tips.append(
            f"**`{name}` failed.** Share the error with the user and suggest Models → MCP → "
            "Restart, or reinstall from the store. Do not invent tool results."
        )
    return "\n".join(tips)


def format_tool_failure(
    server_name: str,
    tool_name: str,
    exc: BaseException,
    spec: dict[str, Any] | None = None,
) -> str:
    spec = spec or {}
    raw = str(exc).strip() or type(exc).__name__
    hint = hint_for_error(
        raw,
        name=server_name,
        transport=str(spec.get("transport") or ""),
        url=str(spec.get("url") or ""),
    )
    return (
        f"MCP tool `{server_name}/{tool_name}` failed: {raw}\n\n"
        f"How to fix (tell the user clearly):\n{hint}"
    )
