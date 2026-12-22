# agent-emin-de

The personal agent of `eminogrande`: one server agent that plans work, dispatches it to parallel workers and keeps what it learned. This page is the status quo on 2026-12-21. What is planned is listed separately and labelled as not built.

- **Server agent** (this repository, Node) · what runs today, below.
- **Pi assistant trial** (Python, `emin/`) · local WhatsApp chat, voice, notes, reminders and a review-only Inbox. Moved to [`docs/PI-TRIAL.md`](docs/PI-TRIAL.md); runtime design in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- **Model choice** belongs to the router service. The agent sends every request to one model name and never picks a model, effort or provider.
- **Dispatch** is the agent's own job: it decides which tasks go to which worker.

## Status quo

| Part | State | Evidence |
| --- | --- | --- |
| Daemon, Unix-socket control plane, CLI and REPL | Runs | `test/swarm.test.mjs`, `test/commands.test.mjs` |
| One lead, named orchestrators, parallel workers, scheduled jobs | Runs | `test/orchestrations.test.mjs`, `test/parallel-inbox.test.mjs` |
| Bounded auto-resume after a `turn_limit` failure | Runs | `test/supervisor*.test.mjs` |
| Shared memory (OptMem), message bus, pinned skills | Runs | `test/optmem.test.mjs`, `test/skills.test.mjs` |
| Deferred MCP bridge, in and out | Runs, no external service configured | `test/mcp-client.test.mjs`, `test/swarm-mcp.test.mjs` |
| One router model for every role | Runs | `src/models.mjs` |
| Harness and replay benchmarks | Scripts only, historical receipts | `src/harness-bench.mjs`, `src/reinforce.mjs`, `docs/*_BENCHMARK*.md` |
| Unified recall over memory, transcripts, skills and Git history | Not built | step 3 below |
| Session handoffs, archive, weekly lead reset | Not built | step 4 below |
| Skill usefulness audit | Not built; skills are stored and pinned, never scored | [issue 46](https://github.com/eminogrande/agent-emin-de/issues/46) |
| Job migration into fresh per-run sessions | Not built | step 6 below |
| Deploy on merge | Not installed; the server is updated by hand | step 7 below |

Local `npm test`: 108 tests, 107 passed, 1 skipped (needs `ROUTER_PAYMENTREQUIRED_API_KEY`). Python suite in `tests/`: 237 tests, 10 skipped. Both run in [GitHub Actions](.github/workflows/agent-checks.yml); no workflow deploys. No live server check was made for this page.

### Where it runs today

```mermaid
flowchart TD
    Y["You"] -->|"SSH to a local port"| C2
    subgraph L["ThinkPad, Debian 13"]
        subgraph V["Virtual machine: Cua Desktop image, throwaway overlay"]
            C1["Agent checkout, main branch"] --> C2["Daemon: lead, orchestrators, workers"]
            C2 --> C3["Private socket"]
            C2 --> C4["Workspace"]
        end
        Q["QEMU without root, software emulation"] --- V
    end
    C2 -->|"paid model calls"| R["Router service, picks the model"]
    C2 -.->|"blocked: no GitHub login yet"| G["GitHub: code, issues, test repository"]
    P["Pi 5: WhatsApp assistant, older commit"] -.-> G
    P --> R
    B["pi5-server: private backup of the Pi"] -.-> G
```

Verified on 2026-12-21 in the virtual machine ([issue 47](https://github.com/eminogrande/agent-emin-de/issues/47), [issue 48](https://github.com/eminogrande/agent-emin-de/issues/48)): the daemon runs there from the main branch, answers one real question through the router, and stops honestly when it cannot reach GitHub. Two tests need a faster machine; the Pi still runs an older commit; nothing deploys automatically.


```mermaid
flowchart TD
    U["Owner over SSH or MCP client"] -->|runs| C["swarm CLI and REPL"]
    U -->|runs| A["MCP adapter"]
    C --> S["Private Unix socket"]
    A --> S
    S -->|runs| D["Daemon: lead session"]
    D -->|runs| CMD["Deterministic commands, no model call"]
    D -->|runs| O["Named orchestrators per repository"]
    D -->|runs| W["Parallel workers"]
    O --> W
    W -->|runs| WS["Workspace files"]
    D -->|runs| T["Prompt and watcher dispatch by fixed rules"]
    D -->|runs| J["Scheduled jobs and watchers"]
    D -->|runs| SUP["Supervisor: bounded auto-resume"]
    D -.->|writes| M[("OptMem facts")]
    O -.->|writes| M
    W -->|findings| B["Message bus"]
    D -->|runs| SK["Pinned skills"]
    O --> SK
    W --> SK
    D -->|runs| X["Deferred MCP tools, none configured"]
    D -->|one model name| R["Router service picks the model"]
    O --> R
    W --> R
    D -.->|unified recall, not built| M
    D -.->|handoffs and weekly reset, not built| O
    classDef store fill: #f6f8fa
    class M,WS store
```

Solid lines run today. The planned parts are named as dashed labels and in the [delivery plan](#delivery-plan). Skills are never scored for usefulness ([issue 46](https://github.com/eminogrande/agent-emin-de/issues/46)). Workers and scheduled jobs cannot write OptMem; that is the one enforced rule (`src/hooks.mjs`).

## Target

The agreed flow, 2026-12-21. WhatsApp is left out on purpose; the owner chats with the chief directly for now.

```mermaid
flowchart TD
    O["Owner"] <-->|chat| C["Chief Executive Agent"]
    C -->|discuss and write| I["GitHub issue"]
    I -->|owner approves| R["Repository manager, one per repository"]
    R -->|"dispatch: issue in"| B
    subgraph M["Any machine, chosen by load"]
        K[("One clone of the repository")] -->|own branch and folder| B["Orb: works until done"]
    end
    B -->|opens| P["Pull request with checks"]
    P --> R
    R -->|checks pass, merged| C
    R -->|"checks fail, new orb"| B
    C -->|report| O
    classDef store fill: #f6f8fa
    class K store
```

- **Chief Executive Agent.** The one the owner talks to. Discusses, writes issues, reports back.
- **Repository manager.** One per repository, never ends. Wakes on issues and pull requests, dispatches orbs, reviews, merges or dispatches again.
- **Orb.** One issue, one branch, one folder, no budget. It works until done and always reports back. It ends when the pull request is open. It needs only git and the router, so it runs on any machine.
- **Not built yet:** the issue tool, the orb, the repository manager. Today the daemon has a lead, named orchestrators and workers; see the [status quo](#status-quo).

The earlier one-picture target and its source remain as history: [target-tree.svg](docs/target-tree.svg) · [target-tree.mmd](docs/target-tree.mmd).

## Delivery plan

1. **Done — CLI-only foundation.** Browser chat, passkeys, uploads and wallet routes are gone; `test/slim.test.mjs` pins the removal, `test/ssh-smartcard.test.mjs` pins card-only SSH.
2. **Done — deferred MCP bridge.** Optional HTTP and stdio servers connect without loading every schema into every prompt; tools are namespaced, deferred, role-scoped and bounded.
3. **Next — unified recall.** One search across OptMem facts, archived transcripts, skill titles and Git history, returning evidence instead of trusting old memory.
4. **Planned — session lifecycle.** Open, resume and archive repository sessions; reset with a short handoff; weekly lead reset.
5. **Planned — skill hygiene.** List every stored skill with its last use, keep the useful ones, load bodies on demand.
6. **Planned — job migration.** Move the daily blog, mention watch and provider-credit checks first, then the rest, each in a fresh session.
7. **Proposed, not approved — deployment.** A self-hosted runner on the server would deploy `main` only after tests, keeping card-only SSH and no inbound webhook.

## Owner working rules

Success first, utility focus, atomic tasks, a swarm of workers, and no blanket "keep it disabled" instructions. The repository text that still says otherwise is tracked in [issue 36](https://github.com/eminogrande/agent-emin-de/issues/36).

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

## History

Receipts, not current scores or production claims:

- [`CHANGELOG.md`](CHANGELOG.md) — chronological change history.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — design deep dive; sections 6–7 are unverified history.
- [`docs/HARNESS_BENCHMARK.md`](docs/HARNESS_BENCHMARK.md), [`_ep3`](docs/HARNESS_BENCHMARK_ep3.md), [`_ep4-kimi-ref`](docs/HARNESS_BENCHMARK_ep4-kimi-ref.md), [`_ep4-qwen38-27b`](docs/HARNESS_BENCHMARK_ep4-qwen38-27b.md), [`docs/REINFORCE_BENCHMARK.md`](docs/REINFORCE_BENCHMARK.md), [`docs/LOCAL_ADAPTER_BENCHMARK_ep4.md`](docs/LOCAL_ADAPTER_BENCHMARK_ep4.md), [`docs/TERMINAL_BENCHMARK_emin-swarm.md`](docs/TERMINAL_BENCHMARK_emin-swarm.md) — benchmark receipts; raw JSON in `docs/*-receipt.json`.
- [`bench/harbor-emin/README.md`](bench/harbor-emin/README.md) — isolated Harbor adapter.
- [`docs/session-diagrams/`](docs/session-diagrams/README.md) — 21 design drawings from 12 to 13 December 2026. History only.
- [`docs/PI-TRIAL.md`](docs/PI-TRIAL.md) — the Pi assistant trial.
