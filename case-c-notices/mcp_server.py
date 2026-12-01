"""The same tools as an MCP server (FastMCP), so an MCP client (Claude Desktop, an IDE, another agent) can use them.

    uv sync --extra mcp
    uv run python mcp_server.py            # stdio transport

Tools: get_trip_status, search_policies, draft_notice. Drafts still wait for a person's approval.
"""
from __future__ import annotations

from fastmcp import FastMCP

from notices.assistant import NoticeAssistant
from notices.tools import ToolRunner

mcp = FastMCP("darb-notices")
_bot = NoticeAssistant()
_tools = ToolRunner()


@mcp.tool
def get_trip_status(route: str, date: str) -> str:
    """Status of one Darb route (M1-M4, B10-B60) on one service day (YYYY-MM-DD, 2026-11-01 to 2026-11-15)."""
    return _tools.call("get_trip_status", {"route": route, "date": date})


@mcp.tool
def search_policies(query: str, k: int = 4) -> list[dict]:
    """Search Darb's policy pages (English and Arabic). Superseded and instruction-like passages are left out."""
    hits, _ = _bot.retriever.search(query, k=k)
    return hits


@mcp.tool
def draft_notice(date: str) -> dict:
    """Draft a checked bilingual disruption notice for one service day. It is a draft for a person to approve."""
    return _bot.draft(date).model_dump(mode="json")


if __name__ == "__main__":
    mcp.run()
