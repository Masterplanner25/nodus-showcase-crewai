"""
host.py — embedding harness for crew_flow.nd.

Wires real Nodus companion libraries to show CrewAI parity:
  * nodus-a2a   — AgentCoordinator routes delegation by capability (the "who"),
                  AND the writer coworker is delegated to OVER THE WIRE: the
                  nodus-a2a wire adapter (agent card + HTTP+JSON transport) runs
                  in a2a_server.py, and the manager sends it a real A2A
                  SendMessage instead of an in-process agent_call.
  * nodus-mcp   — an McpClient drives a real tools/call over a stdio transport to
                  a separate MCP server subprocess (mcp_server.py). Nodus is the
                  MCP server; this is a genuine client<->server wire round-trip,
                  the same stdio transport CrewAI's MCP client wraps.
  * core agents — agent_call is the delegated-execution seam; the writer's handler
                  is an A2A client proxy that performs the cross-process round-trip.

A deterministic mock LLM drives the coworker Actions, so it runs with no API key.

Run:
    PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" host.py

Env knobs:
    CREW_GOAL        = the crew's goal (default: a short market brief)
    CREW_MOCK=1      = force the deterministic mock (ignore any provider key)
    A2A_TOKEN        = shared bearer token (default: a fresh per-run token)
    A2A_BIND_HOST    = A2A server bind address (default 127.0.0.1; 0.0.0.0 = all NICs)
    A2A_CONNECT_HOST = host the client dials (default 127.0.0.1; set to the server IP)
"""

import json
import os
import secrets
import subprocess
import sys
import urllib.error

# Dev source must win; the companion packages live in separate repos.
sys.path.insert(0, "C:/dev/Coding Language/src")
sys.path.insert(0, "C:/dev/nodus-a2a")        # flat layout -> import nodus_a2a (COORDINATION layer)
sys.path.insert(0, "C:/dev/nodus-mcp/src")    # where=["src"] -> import nodus_mcp
sys.path.insert(0, "C:/dev/nodus-memory")     # flat layout -> import nodus_memory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # local a2a_client, llm_provider

import a2a_client                                                   # noqa: E402
from nodus.runtime.embedding import NodusRuntime                     # noqa: E402
from nodus.services.agent_runtime import register_agent, unregister_agent  # noqa: E402
from nodus_a2a.registry import AgentRegistry, AgentCapabilitySet     # noqa: E402
from nodus_a2a.coordinator import AgentCoordinator                   # noqa: E402
from nodus_a2a.delegation import DelegationRequest                   # noqa: E402
from nodus_mcp.client import McpClient                               # noqa: E402
from nodus_mcp.stdio import StdioTransport                           # noqa: E402
from nodus_memory import InMemoryStore, MemoryNode, build_path       # noqa: E402

# Crew memory scope (MAS): /memory/{tenant}/crew/{type}/{id}. Mirrors CrewAI's
# LanceDB scope-paths — deterministic scope-addressed recall, no embedder needed.
TENANT = "demo"
CREW_SCOPE_GLOB = f"/memory/{TENANT}/crew/**"   # recursive recall over the crew namespace

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(HERE, "output")
GOAL = os.environ.get("CREW_GOAL", "A one-paragraph brief on electric cargo bikes.")


# The writer coworker's Action now lives in a2a_server.py (served over the wire).
# The reviewer stays a local in-process coworker (registered but unused by the flow).
def reviewer(payload: dict) -> dict:
    return {"role": "reviewer", "content": "Looks accurate; tighten the second sentence."}


def start_a2a_server(token: str) -> tuple[subprocess.Popen, str]:
    """Spawn the writer's A2A endpoint (a2a_server.py) and return (proc, base_url).

    The child binds an ephemeral port and prints 'PORT <n>' to stdout; we read it
    to learn where to send SendMessage requests. The shared bearer `token` is
    handed to the child via env so it can enforce Authorization on /message:send.
    A2A_BIND_HOST (child) / A2A_CONNECT_HOST (parent) default to loopback; set both
    to expose the endpoint cross-machine (bind 0.0.0.0, connect to the host's IP).
    """
    env = dict(os.environ)
    env["A2A_TOKEN"] = token
    proc = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "a2a_server.py")],
        stdout=subprocess.PIPE, env=env, text=True,
    )
    line = proc.stdout.readline().strip()   # blocks until 'PORT <n>'
    if not line.startswith("PORT "):
        proc.terminate()
        raise RuntimeError(f"a2a_server did not report a port (got: {line!r})")
    connect_host = os.environ.get("A2A_CONNECT_HOST", "127.0.0.1")
    return proc, f"http://{connect_host}:{int(line.split()[1])}"


def main() -> int:
    import llm_provider
    chat, label = (None, None) if os.environ.get("CREW_MOCK") == "1" else llm_provider.get_chat()
    print(f"[mode] {'REAL ' + label if chat else 'MOCK (no API key)'}")

    # Crew memory (nodus-memory): a scope-addressed store the coworkers recall from,
    # mirroring CrewAI's memory. Seed one durable style insight under the crew scope;
    # the research finding is written during the flow (see mcp_call).
    mem = InMemoryStore()

    def remember(content: str, addr_type: str, *, source: str, node_type: str = "insight") -> None:
        # Store under a canonical MAS path: /memory/{tenant}/crew/{addr_type}/{id}.
        node = MemoryNode(content=content, user_id=TENANT, node_type=node_type,
                          memory_type="insight", source=source)
        node.path = build_path(TENANT, "crew", addr_type, node.id)
        mem.write(node)
        print(f"[mem] stored under {node.path}", file=sys.stderr)

    remember("House style: a tight single paragraph; lead with the demand trend.",
             "insight", source="crew-config")

    # Bring up the writer's A2A endpoint (separate process, wire adapter). A per-run
    # bearer token is shared with the child; /message:send requires it.
    a2a_token = os.environ.get("A2A_TOKEN") or secrets.token_urlsafe(16)
    a2a_proc, a2a_url = start_a2a_server(a2a_token)
    card = a2a_client.fetch_card(a2a_url)   # discovery: GET the agent card over the wire (public)
    print(f"[a2a] discovered '{card.get('name')}' at {a2a_url}; "
          f"skills: {[s['id'] for s in card.get('skills', [])]}; "
          f"security: {list(card.get('securitySchemes', {}).keys())}", file=sys.stderr)

    # Prove the bearer gate is live: an unauthenticated SendMessage must be rejected.
    try:
        a2a_client.send_message(a2a_url, "writer.compose", {"goal": "probe"}, token=None)
        print("[a2a] WARNING: unauthenticated request was NOT rejected", file=sys.stderr)
    except urllib.error.HTTPError as exc:
        print(f"[a2a] bearer auth enforced: unauthenticated /message:send -> HTTP {exc.code}",
              file=sys.stderr)

    # The 'writer' agent handler is an A2A CLIENT proxy: agent_call(writer, ...) now
    # performs a real cross-process SendMessage (with the bearer token) to the writer
    # endpoint, not a local computation. The reviewer stays in-process (unused).
    def writer_over_a2a(payload: dict) -> dict:
        # Recall crew-scoped memory by MAS path (CrewAI-style) and hand it to the
        # writer as context — the seeded style insight plus any finding stored this run.
        recalled = mem.search_by_path(CREW_SCOPE_GLOB, TENANT, limit=5)
        print(f"[mem] recalled {len(recalled)} node(s) from {CREW_SCOPE_GLOB} by scope path",
              file=sys.stderr)
        enriched = dict(payload)
        enriched["context"] = [n.content for n in recalled]
        return a2a_client.send_message(a2a_url, "writer.compose", enriched, token=a2a_token)

    register_agent("writer", writer_over_a2a, description="writer coworker (delegated over A2A wire)")
    register_agent("reviewer", reviewer, description="reviewer coworker (in-process)")

    rt = NodusRuntime(timeout_ms=None, max_steps=None, allowed_paths=[OUTPUT_DIR])

    # MCP over a real stdio transport: spawn the server subprocess (mcp_server.py)
    # and connect an McpClient. connect() runs server/discover over the wire and
    # registers each discovered tool as mcp.<alias>.<name> in rt.tool_registry;
    # invoking it later performs a genuine tools/call round-trip to the subprocess.
    mcp_client = McpClient()
    mcp_transport = StdioTransport([sys.executable, os.path.join(HERE, "mcp_server.py")])
    mcp_conn = mcp_client.connect(mcp_transport, alias="research", runtime=rt)
    print(f"[mcp] connected over stdio -> {mcp_conn.server_info.get('name','?')} "
          f"{mcp_conn.server_info.get('version','')}; tools: {mcp_conn.registered_tools}",
          file=sys.stderr)

    # A2A delegation routing: a registry of coworker capabilities + a coordinator.
    a2a = AgentRegistry()
    a2a.register(AgentCapabilitySet(agent_id="manager", capabilities=[], load=0.9))
    a2a.register(AgentCapabilitySet(agent_id="researcher", capabilities=["research"], load=0.1))
    a2a.register(AgentCapabilitySet(agent_id="writer", capabilities=["writing"], load=0.2))
    coordinator = AgentCoordinator(a2a, local_agent_id="manager")

    def delegate(capability: str, goal: str) -> str:
        req = DelegationRequest(
            operation={"type": capability, "goal": goal},
            required_capabilities=[capability],
            requesting_agent_id="manager",
            user_id="demo",
        )
        chosen = coordinator.select_agent(req)
        return chosen.agent_id if chosen else "manager"

    def mcp_call(tool: str, topic: str) -> dict:
        # CrewAI's tool loop: discover the menu with a live tools/list, then select.
        # This is a real tools/list round-trip over the same stdio transport.
        listing = mcp_transport.send_request("tools/list", {})
        available = [t.get("name") for t in (listing.get("result") or {}).get("tools", [])]
        print(f"[mcp] tools/list -> {available}; researcher selects '{tool}'", file=sys.stderr)
        if tool not in available:
            return {"ok": False, "text": f"tool '{tool}' not offered by server"}

        # A real tools/call over stdio. Invoking the client-registered handler
        # sends a JSON-RPC request through StdioTransport to the server subprocess
        # and blocks on its response — the actual codec + transport, not in-process.
        result = rt.tool_registry.invoke(f"mcp.research.{tool}", {"topic": topic})
        # tools/call result body: {"content": [{"type":"text","text": ...}], "isError"?: bool}
        is_error = bool(isinstance(result, dict) and result.get("isError"))
        text = ""
        content = result.get("content") if isinstance(result, dict) else None
        if isinstance(content, list) and content and isinstance(content[0], dict):
            text = content[0].get("text", "")
        # the tool returned a dict serialized as text — surface its 'summary'.
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and "summary" in obj:
                text = obj["summary"]
        except (ValueError, TypeError):
            pass
        final = {"ok": not is_error, "text": text or json.dumps(result)}
        # Persist the finding to crew memory under the research scope, so the writer
        # can recall it (alongside the seeded style insight) by scope path.
        if final["ok"]:
            remember(final["text"], "research", source="researcher", node_type="outcome")
        return final

    def headline(content: str) -> str:
        first = (content.strip().splitlines() or [""])[0]
        return (first[:70] + "…") if len(first) > 70 else first

    def write_artifact(workdir: str, role: str, content: str) -> int:
        os.makedirs(workdir, exist_ok=True)
        with open(os.path.join(workdir, f"{role}.md"), "w", encoding="utf-8") as fh:
            fh.write(content)
        return 1

    rt.register_function("crew_goal", lambda: GOAL, arity=0)
    rt.register_function("workdir", lambda: OUTPUT_DIR, arity=0)
    rt.register_function("delegate", delegate, arity=2)
    rt.register_function("mcp_call", mcp_call, arity=2)
    rt.register_function("headline", headline, arity=1)
    rt.register_function("write_artifact", write_artifact, arity=3)

    try:
        result = rt.run_file(os.path.join(HERE, "crew_flow.nd"))
    finally:
        mcp_conn.close()      # terminate the MCP server subprocess (stdin EOF)
        a2a_proc.terminate()  # terminate the A2A server subprocess
        a2a_proc.wait(timeout=5)
        rt.shutdown()
        for name in ("writer", "reviewer"):
            unregister_agent(name)

    sys.stdout.write(result.get("stdout", ""))
    if result.get("stderr"):
        sys.stderr.write(result["stderr"])
    if not result.get("ok", False):
        print("FLOW ERROR:", result.get("error"), file=sys.stderr)
        return 1
    print(f"\nOK. Artifacts in: {OUTPUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
