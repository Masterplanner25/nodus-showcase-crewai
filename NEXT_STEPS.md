# Next steps (tracked): CrewAI showcase

**Status:** Steps 1–4 DONE (real LLM, MCP stdio transport, cross-process A2A with
bearer auth, `tools/list` selection, scope-addressed memory). Remaining: semantic
memory recall (#15), true multi-host delegation, and Skills. Every deepening kept
`crew_flow.nd` byte-for-byte unchanged — the orchestration was already complete in
Nodus; only the host wiring deepened.

## 1. Real LLM coworkers (`nodus-llm`) — ✅ DONE
`host.py` auto-selects real `nodus-llm` coworker handlers (`make_coworker` +
`COWORKER_SYSTEM`) when a provider env var is set, else the mock (via the shared
`llm_provider.py`); `CREW_MOCK=1` forces mock. The research tool stays
deterministic. Run real: `pip install anthropic; $env:ANTHROPIC_API_KEY="..."; python host.py`.

## 2. MCP over a real transport (client → server) — ✅ DONE
`mcp_call` no longer dispatches in-process. `mcp_server.py` runs a `NodusRuntime`
serving `research.lookup` over `nodus_mcp`'s `StdioServerTransport`; `host.py`
spawns it as a child process and connects with a real `McpClient` over a
`StdioTransport`. `connect()` runs `server/discover` over the wire and registers
`mcp.research.research.lookup`; invoking it drives a genuine `tools/call` through
the real codec + transport to the subprocess — matching CrewAI's stdio MCP client.
- **Still open:** for HTTP interop with external clients (Claude/ChatGPT Desktop),
  point at the separate **`nodus-mcp-server`** (official MCP SDK), not `nodus-mcp`'s
  own HTTP transport (which is "MCP-shaped", TD-007).

## 3. Cross-process A2A (the wire protocol) — ✅ DONE
The writer coworker now runs behind the real `nodus-a2a` **wire adapter**:
- `a2a_server.py` runs `A2AHttpServer` (agent card + `codec.py` + HTTP+JSON
  `transport.py`, from the wire-adapter commit `10746ce` in a git worktree at
  `C:/codev/nodus-a2a-wire`) and serves `writer.compose`.
- `host.py` fetches the writer's agent card (`GET /.well-known/agent-card.json`),
  then the `writer` agent handler proxies `agent_call` into a real A2A
  `SendMessage` (`a2a_client.py`, stdlib `urllib`) — cross-process, over the wire.
- Because the wire adapter and the coordination layer share the package name
  `nodus_a2a`, the wire server runs in its own process; the host client speaks the
  wire format directly rather than importing the wire package (avoids the clash).
- This closes the #20 "bifurcated, in-process only" caveat for the writer path.
- **Bearer auth — ✅ DONE.** `ServerConfig.token_validator` gates `/message:send`;
  the host shares a per-run token via env, sends `Authorization: Bearer`, and probes
  that an unauthenticated POST returns HTTP 401. The card advertises `bearer`.
- **Cross-machine bind — ✅ CONFIGURABLE.** `A2A_BIND_HOST` (server) /
  `A2A_CONNECT_HOST` (client) default to loopback; set both to expose the endpoint
  to other machines. Only `127.0.0.1` is exercised here, so true multi-host
  delegation is configured but not proven without a second machine.

## 4. Tools, memory, Skills — ✅ DONE (Skills deferred)
- **`tools/list` selection — DONE.** `mcp_server.py` offers `research.lookup`,
  `research.competitors`, `research.trends`; `mcp_call` issues a live `tools/list`
  over the transport, logs the menu, and selects the capable tool (CrewAI's tool loop).
- **Scope-addressed memory — DONE.** `host.py` uses `nodus-memory`: a seeded style
  insight plus each research finding are stored as `MemoryNode`s under MAS paths
  (`/memory/demo/crew/{type}/{id}`); before the writer runs, the crew namespace is
  recalled by scope glob (`search_by_path("/memory/demo/crew/**", "demo")`) and the
  result is passed into the A2A `SendMessage`. Deterministic path matching, no
  embedder. **Still open (#15):** semantic recall (needs an `EmbeddingProvider`).
- **Skills progressive-disclosure — deferred.** No Nodus equivalent yet; if absorbed,
  it belongs in a Nodus tool/skill library, not this flow.

## 5. Scope to preserve
`crew_flow.nd` is the deliverable and must not change — the orchestration
(delegation + MCP call + execution) is already complete in Nodus. Only the host
wiring (model, transport, A2A endpoint, auth, memory) deepens. All four deepenings
above kept `crew_flow.nd` byte-for-byte unchanged.
