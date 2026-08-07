"""
mcp_server.py — a standalone Nodus MCP server, spoken over stdio.

host.py spawns this as a child process and drives it with a real nodus-mcp
`McpClient` over a `StdioTransport`. This is the *server* half of a genuine
client -> server MCP round-trip: the same newline-delimited JSON-RPC stdio
transport CrewAI's MCP client wraps.

Nodus is the MCP server here in the literal sense: `research.lookup` is
registered in a `NodusRuntime` tool registry, and `nodus_mcp.McpServer`
resolves + invokes it through `runtime.tool_registry` on every `tools/call`.

Run standalone (for a manual REPL, e.g. `nodus-mcp connect` won't reach stdio —
this is spawned, not bound to a port):
    PYTHONPATH="C:/dev/Coding Language/src" python mcp_server.py   # then feed JSON-RPC on stdin
"""

import contextlib
import sys

# Dev source must win; nodus-mcp lives in a separate repo. host.py's env is
# inherited by this child, but we set the path explicitly so the server also
# runs when launched by hand.
sys.path.insert(0, "C:/dev/Coding Language/src")
sys.path.insert(0, "C:/dev/nodus-mcp/src")

from nodus.runtime.embedding import NodusRuntime            # noqa: E402
from nodus_mcp.server import McpServer                      # noqa: E402
from nodus_mcp.server_transport import StdioServerTransport  # noqa: E402


# ---- the research tools — a small menu so the client's tools/list has to *select*.
# research.lookup is the one crew_flow.nd asks for; the others make the menu real.
def research_lookup(args: dict) -> dict:
    topic = args.get("topic", "")
    return {"summary": f"3 sources found on '{topic}'; consensus: demand up ~20% YoY."}


def research_competitors(args: dict) -> dict:
    topic = args.get("topic", "")
    return {"summary": f"Top competitors for '{topic}': 4 incumbents, 2 challengers."}


def research_trends(args: dict) -> dict:
    topic = args.get("topic", "")
    return {"summary": f"Trend signal for '{topic}': search interest up, regulation tightening."}


_TOOL_SCHEMA = {
    "type": "object",
    "properties": {"topic": {"type": "string"}},
    "required": ["topic"],
}
_TOOLS = [
    ("research.lookup", research_lookup, "Look up sources on a topic."),
    ("research.competitors", research_competitors, "Survey competitors for a topic."),
    ("research.trends", research_trends, "Report trend signals for a topic."),
]


def main() -> int:
    # stdout is the response channel — guard construction so nothing but framed
    # JSON-RPC ever reaches it. StdioServerTransport captures sys.stdout.buffer
    # AFTER this block, once stdout is restored.
    with contextlib.redirect_stdout(sys.stderr):
        rt = NodusRuntime(timeout_ms=None, max_steps=None)
        for name, handler, desc in _TOOLS:
            rt.tool_registry.register({
                "name": name, "handler": handler, "description": desc, "schema": _TOOL_SCHEMA,
            })
        server = McpServer(runtime=rt)

    transport = StdioServerTransport()
    print("[mcp-server] serving research.lookup over stdio", file=sys.stderr)
    try:
        # Blocks until the parent closes our stdin (EOF) — clean shutdown.
        transport.serve(server.dispatch)
    finally:
        rt.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
