# Security Policy

## Supported versions

Only the current `master`. This is a demo with no releases.

## Before reporting: what is by design

- **The writer's A2A endpoint is plain HTTP on loopback.** `host.py` gives it a fresh
  bearer token on every run unless you set `A2A_TOKEN`. Setting `A2A_BIND_HOST=0.0.0.0`
  exposes it to your network, with the token unencrypted: put TLS in front of it first.
- **Running `a2a_server.py` by hand without `A2A_TOKEN` turns authentication off.**
- **The agent card at `/.well-known/agent-card.json` is public**, as A2A 1.0 requires.
- **There is no execution sandbox** around the delegated call. The README says so.

A way around the bearer token when one *is* set, or the token or an API key showing up
in the output, is a vulnerability: please report it.

## Reporting a vulnerability

Please **do not** open a public GitHub issue. Use
[private vulnerability reporting](https://github.com/Masterplanner25/nodus-showcase-crewai/security/advisories/new).

Include a description, steps to reproduce, and the potential impact.

A vulnerability in a package this demo installs belongs to that package's repository:
[Nodus](https://github.com/Masterplanner25/Nodus),
[nodus-a2a](https://github.com/Masterplanner25/nodus-a2a),
[nodus-a2a-wire](https://github.com/Masterplanner25/nodus-a2a-wire),
[nodus-mcp](https://github.com/Masterplanner25/nodus-mcp) or
[nodus-memory](https://github.com/Masterplanner25/nodus-memory).
