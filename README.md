# Showcase: a CrewAI hierarchical crew, as a Nodus flow — with MCP + A2A parity

A small, **runnable** demonstration that CrewAI's two headline capabilities —
**hierarchical delegation** and **MCP / A2A interoperability** — are covered by
strict Nodus (core + companions), using the real `nodus-a2a` and `nodus-mcp`
packages. A showcase, not a product.

> The audit (`C:\codev\Crewai research\CREWAI_ARCHITECTURAL_AUDIT.md`) found that
> CrewAI's hierarchical mode builds a manager that **delegates** to coworkers via
> a blocking, role-matched `DelegateWorkTool` (§5), wraps an **MCP client**
> (stdio/SSE/streamable-HTTP, §9), and an **A2A client** on `a2a-sdk` (§16) — but
> that "the true Runtime layer" lives in CrewAI's closed cloud. Nodus *is* that
> runtime layer. This shows the delegation + interop pieces running on it.

---

## The point in one screen

`crew_flow.nd` (39 lines) runs a manager-led crew:

```
manager goal: A one-paragraph brief on electric cargo bikes.
manager -> delegate(research) -> researcher     # A2A coordinator picks the agent
[researcher] mcp tools/call research.lookup -> 3 sources found ...; demand up ~20% YoY.   # MCP round-trip over stdio
manager -> delegate(writing) -> writer          # writer runs behind an A2A wire endpoint
[writer] Brief: A one-paragraph brief on electric cargo bikes.   # returned via A2A SendMessage
crew done: delegated to [researcher, writer] via A2A coordinator; 1 tool over MCP
```

Five CrewAI mechanisms, five Nodus surfaces:

| CrewAI mechanism | Nodus surface (real package) |
|---|---|
| Hierarchical **delegation** routing (manager → coworker by role) | **`nodus-a2a`** `AgentCoordinator.select_agent` picks the capable, lowest-load agent |
| **DelegateWorkTool** blocking `execute_task` | **`nodus-a2a` wire adapter** — the manager sends a bearer-authenticated A2A `SendMessage` to the writer's HTTP endpoint (agent card + codec + transport); cross-process, not in-process (#20) |
| **MCP client** `tools/list` → `tools/call` over stdio | **`nodus-mcp`** `McpClient` → `StdioTransport` → a separate `McpServer` subprocess; the researcher lists the tool menu and selects, then a genuine client↔server round-trip (#21) |
| **Memory** scope-path recall (LanceDB scope-paths) | **`nodus-memory`** MAS `build_path` + `search_by_path` — the crew stores findings under `/memory/demo/crew/**` and the writer recalls them by scope glob (#15) |
| **Tool auth** on the delegated endpoint | **`nodus-a2a`** `ServerConfig.token_validator` — `/message:send` requires `Authorization: Bearer`; the card advertises the `bearer` security scheme |

### Run it (no API key needed)

```powershell
cd C:\codev\nodus-showcase-crewai
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" host.py
```

The harness puts the *coordination* `nodus-a2a` (`C:\dev\nodus-a2a`) and
`nodus-mcp` (`C:\dev\nodus-mcp\src`) on the path, then spawns **two child
processes**: `mcp_server.py` (the MCP server, reached with a real `McpClient`
over stdio) and `a2a_server.py` (the writer's A2A endpoint, reached with a real
A2A `SendMessage` over HTTP). A deterministic mock LLM drives the coworker
Actions. Output (`writer.md`) lands in `output/`.

**One-time setup — the A2A wire adapter.** The writer endpoint runs the *original*
nodus-a2a wire protocol layer, which the local package later replaced with the
coordination layer. Check it out to a git worktree at the path `a2a_server.py`
expects:

```powershell
cd C:\dev\nodus-a2a
git worktree add C:\codev\nodus-a2a-wire 10746ce   # the wire-adapter commit
```

**Real model (wired):** set a provider env var and the `writer` (in `a2a_server.py`)
and `reviewer` coworkers call a real model via `nodus-llm`; the delegation, A2A,
and MCP paths are unchanged. `pip install anthropic; $env:ANTHROPIC_API_KEY="..."; python host.py`.
`CREW_MOCK=1` forces the mock.

---

## How the parity is real (not hand-waved)

- **MCP is a genuine protocol round-trip over stdio, menu and all.** The research
  tools are registered in a `NodusRuntime` tool registry inside a **separate server
  process** (`mcp_server.py`), which serves MCP via `nodus_mcp`'s
  `StdioServerTransport`. The host connects with a real `McpClient` over a
  `StdioTransport`: `connect()` runs `server/discover`, then `mcp_call` issues a live
  **`tools/list`** (the server offers `research.lookup`, `research.competitors`,
  `research.trends`), selects the capable tool — CrewAI's tool loop — and drives an
  actual **`tools/call`** JSON-RPC request through the real codec + transport to the
  subprocess, which invokes the tool via `runtime.tool_registry` and returns an MCP
  content envelope. Full **client ↔ server** path, not in-process dispatch.
- **Delegation routing is the real A2A coordinator.** `delegate()` builds a
  `DelegationRequest` and calls `AgentCoordinator.select_agent`, which uses
  `AgentRegistry.find_capable` (capability subset + lowest load) — exactly CrewAI's
  role-match-and-pick, minus the closed cloud.
- **Delegated execution is a real, authenticated A2A wire round-trip.** The writer
  coworker runs in a separate process (`a2a_server.py`) behind `nodus-a2a`'s wire
  adapter — `A2AHttpServer` with the real agent card, codec, and HTTP+JSON transport.
  The host fetches the writer's **agent card** (`GET /.well-known/agent-card.json`),
  then `agent_call(writer, ...)` dispatches through a client proxy that POSTs an A2A
  `SendMessage` (a `DataPart` tool-call envelope) to `/message:send` with an
  `Authorization: Bearer` token; the server validates it (`ServerConfig.token_validator`
  — an unauthenticated POST gets HTTP 401, which the host probes and logs), decodes
  the message with the real codec, invokes `writer.compose`, and returns an AGENT
  `Message`. Same wire surface CrewAI's `a2a-sdk` client speaks; the work crosses a
  process boundary.
- **Memory recall is scope-addressed, like CrewAI's.** The crew stores a seeded
  style insight and each research finding as `nodus-memory` `MemoryNode`s under MAS
  paths (`build_path("demo", "crew", …)` → `/memory/demo/crew/{type}/{id}`). Before
  the writer runs, the host recalls the crew namespace by scope glob
  (`search_by_path("/memory/demo/crew/**", "demo")`) and passes the recalled context
  into the A2A `SendMessage` — mirroring CrewAI's LanceDB scope-path memory. This is
  deterministic path matching (no embedder needed); semantic recall would add one.

---

## Honest caveats (per `Nodus_Strict_Ecosystem_Coverage.md`)

- **A2A now spans both layers, from two repos.** Routing uses the local Tier-2
  `AgentCoordinator` (in-process capability match); delegated *execution* uses the
  original `nodus-a2a` **wire protocol** (agent cards, codec, HTTP+JSON transport —
  the `a2a-sdk` analog), which the local package later replaced. The demo runs the
  wire adapter from a git worktree (commit `10746ce`); because both layers share the
  package name `nodus_a2a`, the wire server runs in its own process and the host's
  A2A client speaks the wire format directly (`a2a_client.py`, stdlib `urllib`) to
  avoid the clash. This closes the #20 "bifurcated, in-process only" caveat for the
  writer path. **Bearer auth is on** (`ServerConfig.token_validator`); the bind host
  is configurable (`A2A_BIND_HOST` / `A2A_CONNECT_HOST`, default loopback) so the
  endpoint *can* serve other machines — though the demo only exercises `127.0.0.1`,
  so true cross-machine delegation is configured but not proven here.
- **The MCP transport here is stdio** (spawned-child, newline-delimited JSON-RPC) —
  a real client↔server round-trip, and the transport CrewAI's stdio MCP client uses.
  `nodus-mcp`'s own **HTTP** transport is "MCP-shaped" (single-POST, `server/discover`),
  not official Streamable-HTTP/SSE; production HTTP interop with external clients
  (Claude/ChatGPT Desktop) rides on the separate `nodus-mcp-server` (#21).
- **No execution sandbox** around the delegated call; **no budget governor** (#25).
  The model Actions are mock unless a provider key is set — see NEXT_STEPS.

CrewAI's *gaps* vs its peers — sandboxing, a real scheduler, durable graph
execution — are exactly the runtime layer Nodus supplies and CrewAI offloads.

## Files

| File | What |
|---|---|
| `crew_flow.nd` | The Nodus flow — manager delegates, coworker uses an MCP tool, writer executes. Frozen; unchanged since v1. |
| `host.py` | The orchestrator: A2A `AgentCoordinator` routing, an `McpClient` over stdio, `nodus-memory` scope store, the writer A2A client proxy; spawns both server subprocesses; mock/real LLM. |
| `mcp_server.py` | The MCP **server** subprocess — a `NodusRuntime` serving `research.lookup` + two more tools over `StdioServerTransport`. |
| `a2a_server.py` | The writer's A2A **endpoint** subprocess — `nodus-a2a`'s wire adapter (`A2AHttpServer`) serving `writer.compose`. |
| `a2a_client.py` | A minimal A2A 1.0 wire **client** (stdlib `urllib`): agent-card discovery + `SendMessage`. |
| `NEXT_STEPS.md` | Remaining fidelity: cross-machine A2A + bearer auth, tools/memory. |
| `output/` | Generated artifact. |
