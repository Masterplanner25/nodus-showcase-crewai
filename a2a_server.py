"""
a2a_server.py — the `writer` coworker, exposed as a real A2A wire endpoint.

host.py spawns this as a child process. It runs nodus-a2a's *wire adapter*
(agent cards, codec, HTTP+JSON transport — the a2a-sdk analog) and serves the
`writer.compose` tool over A2A 1.0. The manager (host) then delegates to the
writer *over the wire* via a SendMessage, instead of an in-process agent_call.
This closes the #20 "bifurcated, in-process only" caveat for the demo.

The wire adapter is the original nodus-a2a protocol layer, checked out to a git
worktree at `C:/codev/nodus-a2a-wire` (commit 10746ce). The local
`C:/dev/nodus-a2a` package was later replaced by the coordination layer, so the
wire adapter and the coordinator now have the same package name (`nodus_a2a`);
running the wire server in its own process keeps the two from colliding.

Protocol: binds an ephemeral port, prints `PORT <n>` to stdout so the parent can
find it, then serves until terminated. The model Action (mock/real LLM) is
selected here, independently, from the same env the host reads.
"""

import os
import sys
import time

# The wire adapter lives in a sibling worktree; it is standalone (no nodus dep).
# llm_provider.py is shared with the host for real-LLM mode.
sys.path.insert(0, "C:/codev/nodus-a2a-wire/src")   # wire nodus_a2a
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # llm_provider

from nodus_a2a import A2AHttpServer, ServerConfig   # noqa: E402


# ---- the writer Action (same behaviour as the in-process mock, now server-side)
WRITER_SYSTEM = "You are a writer. Using the provided research, write a tight one-paragraph brief."


def _mock_writer(payload: dict) -> dict:
    research = payload.get("research", "")
    return {"role": "writer", "content": (
        f"Brief: {payload.get('goal','')}\n\nBased on research [{research}], the market "
        "is growing; key drivers are last-mile delivery and urban regulation."
    )}


def _make_writer():
    """Return (handler, mode_label): real nodus-llm handler if configured, else mock."""
    import llm_provider
    chat, label = (None, None) if os.environ.get("CREW_MOCK") == "1" else llm_provider.get_chat()
    if chat is None:
        return _mock_writer, "MOCK"

    def handler(payload: dict) -> dict:
        # payload["context"] carries crew memory recalled by the host over scope path.
        context = payload.get("context") or []
        ctx = ("\ncrew memory:\n" + "\n".join(f"- {c}" for c in context)) if context else ""
        user = f"goal: {payload.get('goal','')}\nresearch: {payload.get('research','')}{ctx}"
        return {"role": "writer", "content": chat(WRITER_SYSTEM, user)}

    return handler, f"REAL {label}"


def main() -> int:
    writer, mode = _make_writer()

    # The A2A server dispatches a tools/call to invoke(name, args). One tool here.
    tools = [{
        "name": "writer.compose",
        "description": "Compose a tight one-paragraph brief from a goal and research.",
        "tags": ["writing"],
        "deprecated": False,
        "metadata": {},
    }]
    tool_names = ["writer.compose"]

    def invoke(name: str, args: dict) -> object:
        if name != "writer.compose":
            raise KeyError(name)
        return writer(args)

    # Bearer auth (A2A §F): if the parent shares a token, require it on /message:send.
    # The public agent card stays unauthenticated (pre-negotiation discovery step).
    token = os.environ.get("A2A_TOKEN")
    token_validator = (lambda t: t == token) if token else None

    # Bind host: 127.0.0.1 (loopback) by default; set A2A_BIND_HOST=0.0.0.0 to accept
    # cross-machine delegation (only sensible together with a bearer token).
    bind_host = os.environ.get("A2A_BIND_HOST", "127.0.0.1")

    config = ServerConfig(
        base_url="http://127.0.0.1",   # advertised in the agent card (informational; the parent already knows the real URL)
        agent_name="writer-agent",
        agent_description="A writer coworker exposed over the A2A wire protocol.",
        agent_version="0.1.0",
        provider_org="nodus-showcase",
        token_validator=token_validator,
        host=bind_host,
        port=0,   # OS assigns a free port
    )
    server = A2AHttpServer(config, invoke, tool_names, tools)
    server.serve_in_thread()

    # Wait for the bind, then advertise the port to the parent on stdout.
    while server.port == 0:
        time.sleep(0.005)
    auth = "bearer" if token_validator else "none (dev)"
    print(f"[a2a-server] writer.compose over A2A wire; mode: {mode}; bind: {bind_host}; auth: {auth}",
          file=sys.stderr)
    print(f"PORT {server.port}", flush=True)

    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
