# agent-emin-de

The personal agent of `eminogrande`. This page says what works today, what is missing and what is old. Everything else lives in `docs/` and `CHANGELOG.md`.

## The MVP

One sentence: **I tell the chief what I want, we write an issue, an orb does it on its own branch and comes back with a pull request.**

- The Chief Executive Agent is the one I talk to. It discusses and writes issues and reports back.
- A repository manager, one per repository, never ends. It wakes on issues and pull requests, dispatches orbs, reviews and merges or sends another orb.
- An orb takes one issue, owns one branch and one folder, works until done, opens the pull request and ends. It needs only git and the router, so it can run on any machine.

```mermaid
flowchart TD
    Y["You"] -->|"SSH to a local port"| C2["Daemon: lead, orchestrators, workers"]
    subgraph VM["Virtual machine: Cua Desktop image, throwaway overlay"]
        C1["Agent checkout, main branch"]
        C3["Private socket"]
        C4["Workspace"]
        C2
    end
    C1 --> C2
    C2 --> C3
    C2 --> C4
    Q["QEMU without root, software emulation"] --> C1
    C2 -->|"paid model calls"| R["Router service, picks the model"]
    C2 -.->|"blocked: no GitHub login yet"| G["GitHub: code, issues, test repository"]
    P["Pi 5: WhatsApp assistant, older commit"] -.-> G
    P --> R
    B["pi5-server: private backup of the Pi"] -.-> G
```

## What works today

| Part | State | Proof |
| --- | --- | --- |
| Daemon with one lead, named orchestrators and parallel workers | Works | `test/swarm.test.mjs`, `test/orchestrations.test.mjs`, `test/parallel-inbox.test.mjs` |
| Private socket, CLI and MCP adapter, no open port | Works | `test/commands.test.mjs`, `test/swarm-mcp.test.mjs` |
| Bounded auto-resume after a `turn_limit` failure | Works | `test/supervisor*.test.mjs` |
| Shared memory, message bus, pinned skills | Works | `test/optmem.test.mjs`, `test/skills.test.mjs` |
| Deferred MCP bridge | Works, no external service connected | `test/mcp-client.test.mjs` |
| One router model for every role; the agent picks no model | Works | `src/models.mjs` |
| Runs on a clean machine, answers a real question through the router | Works, slowly without hardware virtualization | [issue 47](https://github.com/eminogrande/agent-emin-de/issues/47), [issue 48](https://github.com/eminogrande/agent-emin-de/issues/48) |
| `npm test` on the laptop | 108 tests, 107 pass, 1 needs a router key | this repository |

## What is missing for the MVP

| Step | State | Issue |
| --- | --- | --- |
| The chief can read and write GitHub issues | Missing | none yet |
| GitHub login inside a fresh machine | Missing; the clean-machine run stopped here | none yet |
| One issue becomes one branch and one isolated session (the orb) | Missing | none yet |
| A finished session opens a pull request | Missing | none yet |
| A repository manager reviews and merges or sends another orb | Missing | none yet |
| A terminal view of the lead, managers and orbs | Missing | none yet |
| All tools on the Pi first, then spread to other machines | Missing | none yet |
| Deploy on merge | Not installed; the server is updated by hand | none yet |

Known defects found on 2026-12-21: the daemon refuses to start as a normal user without three path variables ([issue 49](https://github.com/eminogrande/agent-emin-de/issues/49)); one test has a five-second limit that fails on slow machines ([issue 50](https://github.com/eminogrande/agent-emin-de/issues/50)).

## Where it runs today

- **ThinkPad, in a throwaway virtual machine** (Cua Desktop image, QEMU without root). The agent is checked out at main, the daemon runs, and I reach it over SSH. This is the test machine.
- **Pi 5.** Runs the Python WhatsApp assistant from an older commit, eight commits behind, docs only. Services there are partly failed. Not part of the MVP.
- **Server `agent.emin.de`.** The Node daemon in production use. Not checked in this session.

## The target flow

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

## Next step

One issue at a time. The first missing step of the MVP is GitHub access for the chief. The open queue is [issues 49 and 50](https://github.com/eminogrande/agent-emin-de/issues?q=is%3Aissue+is%3Aopen) and the gap list above.

## Where the rest went

- [`docs/OPERATIONS.md`](docs/OPERATIONS.md) — run, security, CLI, MCP and source map.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — design; sections 6–7 are unverified history.
- [`docs/PI-TRIAL.md`](docs/PI-TRIAL.md) — the Pi assistant trial (old).
- [`CHANGELOG.md`](CHANGELOG.md) — every change, newest first.
- [`docs/session-diagrams/`](docs/session-diagrams/README.md) and `docs/*BENCHMARK*` — old receipts, not current behavior.
