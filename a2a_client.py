"""
a2a_client.py — a minimal A2A 1.0 wire client (stdlib urllib only).

The nodus-a2a wire adapter ships a real *server* (A2AHttpServer) but no client
class, so a faithful client is an HTTP POST of A2A-shaped JSON that the server's
real codec decodes — exactly what an a2a-sdk-style client does. Speaking the wire
format by hand here (rather than importing the wire `nodus_a2a`) also keeps the
host process free of a package-name clash: the host already imports the
*coordination* `nodus_a2a` (AgentCoordinator) for delegation routing.

Wire shapes (A2A 1.0 / HTTP+JSON):
  GET  /.well-known/agent-card.json         -> AgentCard
  POST /message:send  {"message": {...}}    -> {"message": {...}}
Parts are camelCase: a tool call is a DataPart {"data": {"tool", "args"}}.
"""

import json
import urllib.error
import urllib.request
import uuid

CONTENT_TYPE = "application/a2a+json"
A2A_VERSION = "1.0"


def fetch_card(base_url: str, *, timeout: float = 10.0) -> dict:
    """GET the public Agent Card (discovery — no auth, pre-negotiation)."""
    req = urllib.request.Request(
        base_url.rstrip("/") + "/.well-known/agent-card.json",
        method="GET",
        headers={"A2A-Version": A2A_VERSION},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def send_message(
    base_url: str, tool: str, args: dict, *, token: str | None = None, timeout: float = 60.0
) -> dict:
    """POST a SendMessage that dispatches `tool` with `args`; return the result payload.

    Builds a real A2A Message with a DataPart tool-call envelope, sends it over
    HTTP to the agent's /message:send endpoint, and unwraps the AGENT response
    Message's first Part. Raises RuntimeError if the agent returns an error Part.
    A bearer `token`, when given, is sent as `Authorization: Bearer <token>`.
    """
    body = {
        "message": {
            "messageId": uuid.uuid4().hex,
            "role": "ROLE_USER",
            "parts": [
                {
                    "data": {"tool": tool, "args": args},
                    "mediaType": "application/json",
                }
            ],
        }
    }
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": CONTENT_TYPE, "A2A-Version": A2A_VERSION}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        base_url.rstrip("/") + "/message:send",
        data=data,
        method="POST",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read())

    parts = (payload.get("message") or {}).get("parts") or []
    for part in parts:
        if "data" in part:
            data_val = part["data"]
            if isinstance(data_val, dict) and "error" in data_val and "content" not in data_val:
                raise RuntimeError(f"A2A agent error: {data_val.get('error')}")
            return data_val
        if "text" in part:
            return {"content": part["text"]}
    raise RuntimeError("A2A response had no usable Part")
