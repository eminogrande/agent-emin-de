# Session diagrams · 12 to 13 December 2026

Twenty-one architecture diagrams drawn in one design session, in the order they were drawn, with the Mermaid source
for each. The session started from the question which local model fits a Raspberry Pi 5 16 GB and ended with the
module map that became [`docs/ASSISTANT-MAP.md`](../ASSISTANT-MAP.md) (row 21).

These are historical design drawings, not current behaviour. For what runs today read
[`docs/ASSISTANT-MAP.md`](../ASSISTANT-MAP.md), [`docs/DECISIONS.md`](../DECISIONS.md) and [`docs/LOCAL-TOOLS.md`](../LOCAL-TOOLS.md).

## Drawings

| # | Diagram | What it shows |
|---:|---|---|
| 01 | [Hermes Agent with Nanbeige 4.3 3B](diagrams/01-hermes-agent-nanbeige-4-3-3b.png) | Telegram / API / scheduled jobs into Hermes, local MCP tools, research and reasoning agents. |
| 02 | [Pi 5 with Nanbeige, memory, MCP and Hermes](diagrams/02-pi5-nanbeige-memory-mcp-hermes.png) | The first Pi sketch: always-on agent with persistent memory and router access. |
| 03 | [CEA with three project managers and six worker roles](diagrams/03-cea-three-pmas-six-worker-roles.png) | Chief Executive Agent over Software, Personal and Business managers, each with worker roles. |
| 04 | [Agent harness with memory, durable jobs and x402 wallet](diagrams/04-agent-harness-memory-jobs-wallet-x402.png) | The harness replaced Hermes: OptMem, durable jobs, agent wallet, browser, vault, router. |
| 05 | [CEA, project managers and one shared wallet](diagrams/05-cea-project-managers-shared-wallet.png) | Minimal Python CEA with project managers paying models and tools from one wallet. |
| 06 | [Minimal Python harness: knowledge, actions, organization](diagrams/06-minimal-python-harness-knowledge-actions-organization.png) | CEA split into knowledge, actions and organization, with calendar, to-do lists and workers. |
| 07 | [Visa application with a daily status check](diagrams/07-visa-application-daily-status-check.png) | Durable job: apply, sleep until tomorrow, check status, notify when action is required. |
| 08 | [CEA creating managers and isolated Orb workers on demand](diagrams/08-cea-on-demand-managers-orb-workers.png) | Always-available CEA, on-demand project manager, workers including an isolated Orb, paid tools. |
| 09 | [Visa request delegated end to end](diagrams/09-visa-request-durable-delegated-job.png) | The same visa job as a sequence: discover tools, submit, daily check, notify, save lessons. |
| 10 | [Mac trial with free and paid Auto](diagrams/10-mac-trial-free-and-paid-auto.png) | First local run on the Mac instead of the Pi, free Auto with a shared wallet for paid calls. |
| 11 | [Request routing: direct, Auto or tiny local model](diagrams/11-request-routing-direct-auto-local.png) | Status, wallet and steering bypass inference; funded wallet enables paid Auto; tiny local model offline. |
| 12 | [Inbox with Eisenhower priority and Auto dispatch](diagrams/12-inbox-eisenhower-auto-router-dispatch.png) | Ideas and backlog, prioritized tasks, local execution or Auto, managers and workers. |
| 13 | [Local decision model with optional Auto planning](diagrams/13-local-decision-model-auto-planning.png) | Memory and corrections feed a local decision model; uncertain requests go to an Auto planning model. |
| 14 | [Full assistant: conversation, memory, managers, tools](diagrams/14-full-assistant-conversation-memory-tools.png) | The wide map: LFM3 Audio, CEA, OptMem, E5 intent, managers, workers, wallet, router, tools. |
| 15 | [Pi with LFM3 dispatch and a shared wallet](diagrams/15-pi-lfm3-dispatch-shared-wallet-orbs.png) | WhatsApp into Pi LFM3, dispatch to memory, Inbox, Auto Router, cloud Orbs, GitHub, browser and vault. |
| 16 | [Independent wallet with optional Nuri passkey](diagrams/16-independent-wallet-optional-nuri-passkey.png) | Name-bound PaymentRequired passkey, separate Nuri wallet, verified paying address. |
| 17 | [What was live on the Pi on 13 December](diagrams/17-pi-live-and-unpaired.png) | Local LFM3 and unpaired wallet, 11 hosted operations, GitHub and Orbs, Circle and Treg. |
| 18 | [Executive agent with every module](diagrams/18-executive-agent-all-modules.png) | LFM3 Audio, CEA, E5, reminders, wallet, Inbox, OptMem, router, discovery, reflection, managers, workers. |
| 19 | [How a reply is decided: fixed, learned or LFM3](diagrams/19-reply-decided-fixed-learned-or-lfm3.png) | Hard-coded match first, then E5 classifier with owner corrections, then LFM3 1.7B. |
| 20 | [Modular offline brain with local or hosted tools](diagrams/20-modular-offline-brain-tools-services.png) | Local CEA and E5, each tool local or hosted, wallet and external tools online. |
| 21 | [Assistant map: local and hosted tools](diagrams/21-assistant-map-local-and-hosted-tools.png) | The map that became docs/ASSISTANT-MAP.md: offline CLI and MCP, wallet, hosted tools, GitHub, Gmail, Treg, Circle. |
| 01 | [01-hermes-agent-nanbeige-4-3-3b.mmd](diagrams/01-hermes-agent-nanbeige-4-3-3b.mmd) |
| 02 | [02-pi5-nanbeige-memory-mcp-hermes.mmd](diagrams/02-pi5-nanbeige-memory-mcp-hermes.mmd) |
| 03 | [03-cea-three-pmas-six-worker-roles.mmd](diagrams/03-cea-three-pmas-six-worker-roles.mmd) |
| 04 | [04-agent-harness-memory-jobs-wallet-x402.mmd](diagrams/04-agent-harness-memory-jobs-wallet-x402.mmd) |
| 05 | [05-cea-project-managers-shared-wallet.mmd](diagrams/05-cea-project-managers-shared-wallet.mmd) |
| 06 | [06-minimal-python-harness-knowledge-actions-organization.mmd](diagrams/06-minimal-python-harness-knowledge-actions-organization.mmd) |
| 07 | [07-visa-application-daily-status-check.mmd](diagrams/07-visa-application-daily-status-check.mmd) |
| 08 | [08-cea-on-demand-managers-orb-workers.mmd](diagrams/08-cea-on-demand-managers-orb-workers.mmd) |
| 09 | [09-visa-request-durable-delegated-job.mmd](diagrams/09-visa-request-durable-delegated-job.mmd) |
| 10 | [10-mac-trial-free-and-paid-auto.mmd](diagrams/10-mac-trial-free-and-paid-auto.mmd) |
| 11 | [11-request-routing-direct-auto-local.mmd](diagrams/11-request-routing-direct-auto-local.mmd) |
| 12 | [12-inbox-eisenhower-auto-router-dispatch.mmd](diagrams/12-inbox-eisenhower-auto-router-dispatch.mmd) |
| 13 | [13-local-decision-model-auto-planning.mmd](diagrams/13-local-decision-model-auto-planning.mmd) |
| 14 | [14-full-assistant-conversation-memory-tools.mmd](diagrams/14-full-assistant-conversation-memory-tools.mmd) |
| 15 | [15-pi-lfm3-dispatch-shared-wallet-orbs.mmd](diagrams/15-pi-lfm3-dispatch-shared-wallet-orbs.mmd) |
| 16 | [16-independent-wallet-optional-nuri-passkey.mmd](diagrams/16-independent-wallet-optional-nuri-passkey.mmd) |
| 17 | [17-pi-live-and-unpaired.mmd](diagrams/17-pi-live-and-unpaired.mmd) |
| 18 | [18-executive-agent-all-modules.mmd](diagrams/18-executive-agent-all-modules.mmd) |
| 19 | [19-reply-decided-fixed-learned-or-lfm3.mmd](diagrams/19-reply-decided-fixed-learned-or-lfm3.mmd) |
| 20 | [20-modular-offline-brain-tools-services.mmd](diagrams/20-modular-offline-brain-tools-services.mmd) |
| 21 | [21-assistant-map-local-and-hosted-tools.mmd](diagrams/21-assistant-map-local-and-hosted-tools.mmd) |

## Sources without a drawing

Two Mermaid blocks from the session were never rendered. They are kept as source only.

| Source | Session time (UTC) | What it shows |
|---|---|---|
| [s1-minimal-python-agent-free-and-paid-auto.mmd](diagrams/s1-minimal-python-agent-free-and-paid-auto.mmd) | 2026-12-12T16:39:04Z | Minimal Python agent, free starter and paid Auto, wallet with passkey PRF, Base Safe and MuSig2. |
| [s2-paymentrequired-1-7b-as-local-brain.mmd](diagrams/s2-paymentrequired-1-7b-as-local-brain.mmd) | 2026-12-12T17:11:36Z | PaymentRequired 1.7B as the local brain: conversation, memory, scheduling, tool discovery, Auto Router, managers and workers. |

## Provenance

- Each PNG was read with OCR and matched to exactly one of the 23 Mermaid blocks in the session transcript.
- The transcript is private and not in this repository: `~/Documents/emin-sessions/2026-12-12-choosing-a-pi-model.md`.
- One byte-identical duplicate was removed before archiving; 21 distinct images remain.
- File names are descriptive slugs, not the session's download names.
