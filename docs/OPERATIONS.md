# Operations

Created: 2026-12-21
Last edited: 2026-12-21

How the server agent is run, secured and extended. This text moved from `README.md` on 2026-12-21 unchanged, so the README can hold only the current state.

## Verified runtime components

- **Daemon and socket.** `src/cli.mjs` runs `swarmd`, serves the Unix-socket HTTP RPC API, and provides the `swarm` CLI/REPL. `src/daemon.mjs` owns the durable harness, SQLite state, orchestrations, workers, watchers, supervisor, OptMem wiring, and MCP tools.
- **Deterministic control.** `src/commands.mjs` handles `/help`, `/status`, `/workers`, and `/hooks` before any model call. They spend no model tokens, so inspection remains available during router outages.
- **Models.** `src/models.mjs` registers exactly one model, `auto`, on `https://auto.paymentrequired.com/v1` (`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`). The router picks the model and the effort for every request, so the harness has no catalog, no per-role model table, no thinking levels, and no failover.
- **Hooks.** `src/hooks.mjs` is an observability registry with one built-in: workers and scheduled jobs cannot write shared memory. Every other guard was removed, so agents may delete, push, deploy, and send freely.
- **Memory, bus, and skills.** OptMem is written only by the Lead and named orchestrators; workers send findings through the FTS5 message bus. Skills are markdown playbooks with explicit per-session or per-worker pinning. `config/settings.json` disables automatic skill injection, so only pinned or requested bodies enter context.
- **Orchestration and recovery.** `src/orchestrations.mjs` validates named orchestrations, worker modes, intervals, and schedules. `src/supervisor.mjs` auto-resumes only bounded `turn_limit` failures and routes terminal notices to the owning conversation. `src/triage.mjs` dispatches prompts and watcher events with deterministic rules only; it makes no model call.
- **MCP.** `src/swarm-mcp.mjs` is a separate stdio MCP server adapter that reaches the same socket over SSH. `src/mcp-client.mjs` is the reverse direction: the daemon connects to optional external HTTP or stdio servers, discovers tools, and exposes them with bounded output.

## Security boundaries

- The control plane is one Unix domain socket, chmod `0600`, with no daemon TCP listener and no separate bearer-token layer. Docker publishes only `127.0.0.1:2222` for SSH.
- `config/sshd_config` allows public-key authentication only, with `sk-ecdsa-sha2-nistp256@openssh.com` as the accepted key type. Root login, passwords, agent forwarding, X11 forwarding, and tunnels are disabled; TCP forwarding is local-only.
- The container drops all capabilities, adds back only what sshd needs, and runs with `no-new-privileges`. Secrets live in environment variables or a mode-`0600` `.env`, never in Git.
- The only enforced rule is memory: workers and scheduled jobs cannot write OptMem. Agents may delete files, force-push, deploy, and send outbound messages; recover with Git, not with hooks.
- MCP adds no port, token, or approval layer. Access to the socket and SSH remains the boundary. External tools are treated as potentially mutating or costly (`replay: "unsafe"`); there is no payment policy or paid-call guard.

## CLI and tests

```sh
cp .env.example .env                       # set OPENAI_API_KEY
chmod 600 .env
npm ci
node src/cli.mjs serve                     # binds the 0600 Unix socket
node src/cli.mjs status                    # JSON status from the socket
node src/cli.mjs ask "/status"             # deterministic, no model call
node src/cli.mjs ask "summarize workers"
node src/cli.mjs steer <workerId> "tighten the test"
npm test                                   # 108 tests, 107 passed, 1 skipped locally
```

The smoke path needs Docker and a physical Nuri card:

```sh
./scripts/init.sh
docker compose up -d --build
./test/smoke.sh
```

## Local testing

`src/cli.mjs` loads a gitignored `.env` from the repository root, so the three variables can live there instead of the shell:

```sh
cp .env.example .env          # then set OPENAI_API_KEY; .env is gitignored
export SWARM_DATA_DIR="$HOME/Developer/swarm-local/data"
export SWARM_WORKSPACE="$HOME/Developer/swarm-local/workspace"
export SWARM_SOCK="$HOME/Developer/swarm-local/swarm.sock"

node src/cli.mjs serve &      # daemon on the 0600 socket
node src/cli.mjs status       # JSON status
node src/cli.mjs ask "one question"
node src/cli.mjs              # interactive REPL
```

Two independent tasks in one `ask` fan out to parallel workers that write into `SWARM_WORKSPACE`. Stop the daemon with `kill %1`; nothing survives except the data directory.

The same daemon is reachable from any MCP client through `src/swarm-mcp.mjs`. Set `SWARM_MCP_SSH_HOST=local` to skip the SSH hop and talk to a daemon on the same machine:

```sh
pi mcp add agent-emin-de --env SWARM_MCP_SSH_HOST=local --env SWARM_MCP_SOCKET="$SWARM_SOCK" -- node "$PWD/src/swarm-mcp.mjs"
pi mcp list   # connected, 7 tools
```

Then `/reload` in an existing session. Tools: `swarm_list`, `swarm_read`, `swarm_prompt`, `swarm_steer`, `memory_wake`, `memory_recall`, `memory_note`.

## Optional MCP configuration

The daemon reads an optional JSON array from `<dataDir>/mcp.json` or `SWARM_MCP_SERVERS`. No external service is configured by default. Keep the file `0600` when it contains credentials; values are literal strings.

```json
[
  {
    "id": "http-example",
    "url": "https://mcp.example.com/mcp",
    "headers": { "Authorization": "Bearer replace-me" }
  },
  {
    "id": "stdio-example",
    "command": "node",
    "args": ["/absolute/path/to/server.mjs"],
    "env": { "EXAMPLE_TOKEN": "replace-me" },
    "roles": ["lead", "orchestrator"]
  }
]
```

Omit `roles` to keep a server master-only (`["lead"]`). Add roles only for services an orchestrator or worker should receive. External schemas stay out of prompts until an agent calls `tool_search`; calls return bounded text, one failing server does not block the others, and shutdown closes every connection. `src/swarm-mcp.mjs` is the separate server adapter that exposes the swarm to an MCP client over SSH; it adds no public port or token.

## Source map

- `src/cli.mjs` — CLI, REPL, and `0600` Unix-socket server.
- `src/daemon.mjs` — durable orchestration, tools, workers, watchers, and startup wiring.
- `src/models.mjs` — the single `auto` model on the auto router.
- `src/hooks.mjs` — hook registry; only shared-memory writes are guarded.
- `src/commands.mjs` — deterministic zero-LLM commands.
- `src/orchestrations.mjs` — named orchestrations and worker validation.
- `src/supervisor.mjs` — bounded turn-limit resume and terminal digests.
- `src/bus.mjs`, `src/optmem.mjs`, `src/memo` — message bus and durable memory.
- `src/skills.mjs`, `src/triage.mjs` — skill storage and prompt/watcher triage.
- `src/swarm-mcp.mjs`, `src/mcp-client.mjs` — MCP server adapter and client bridge.
- `src/reinforce.mjs`, `src/harness-bench.mjs` — benchmark harnesses.
- `config/`, `ops/`, `test/`, `docs/` — runtime config, operations, tests, and documentation.
