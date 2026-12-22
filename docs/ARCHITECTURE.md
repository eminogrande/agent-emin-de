# Architecture, Auto Router, Hooks & Unix Socket

## Typed owner tools

WhatsApp ingestion still deduplicates incoming IDs and verifies the owner. The runner handles a narrow set of explicit requests outside the inbox database transaction. A wallet clarification follows the previous wallet job until a topic change or chat reset. The model never receives a tool schema, grant bearer or approval link. Automatic inference stays local. Remote requests require the owner opt-in, hosted discovery and typed input.

The Pi sends these wallet calls only to `https://wallet.paymentrequired.com/mcp`. The trial installer stores a single numeric IP in the private owner file `paymentrequired-wallet-ip` with mode 0600. The client connects directly on port 443 and verifies the wallet hostname using system trust. It never resolves the public wallet host or follows a redirect. The passkey link uses normal browser DNS.

The anonymous handshake must identify the dedicated AgentCosigner profile, origin `https://passkey.paymentrequired.com` and RP ID `paymentrequired.com`. A second check requires the single wallet tool with only balance and history. The old service on the wallet host fails these checks. The coordinator requests and polls a grant at `https://passkey.paymentrequired.com/mcp`. The owner opens only an exact `/signature/<id>` link on the passkey host. The Pi sends its private wallet key only to the verified wallet endpoint.

A grant request ID and then its bearer occupy one private file in the owner home. The request ID stays off the approval link. A failed poll never retries a payment. A repeated request reuses the pending approval. Once the service reports expiry, ask to connect again for a fresh link.

This preview supports pairing, address display and reads. Auto and Treg price checks never sign or charge. The separate command-line wallet and older experimental pairing protocols do not supply credentials for this route.

## Wallet key derivation and co-signing (session design)

*Status: a design agreed in the December 2026 session. It is not implemented. What the code does today is the pairing path in [One shared CEA wallet](EMIN.md#one-shared-cea-wallet).*

The session design seeds wallet keys from the WebAuthn PRF extension instead of shipping a key to the device. The passkey is created with RP ID `paymentrequired.com`, allowed origin `https://wallet.paymentrequired.com` and user verification required. The PRF output becomes the seed for the private keys and stays in the client: the backend receives no raw private key and logs nothing sensitive. Replaying a pairing response and substituting another credential must both fail. Recovery is verified on a second device before any funding. A login proof never authorizes an unrelated transaction.

On that seed the design keeps passkey PRF, the 2-of-4 Base Safe, Bitcoin 2-of-2 MuSig2, delayed recovery and autonomous spending, and drops the dependency on an external wallet provider. No cryptography runs inside model context. The small local model is only a kickstarter; the wallet pays the router for everything else.

Current behavior is narrower. Pairing still sends a whole derived EVM key to the Pi ([`unlock()`](../emin/pair.py#L27-L50) returns `key.hex()`), the PRF output itself never reaches the Pi, and the multisig design is not integrated. Bitcoin MuSig2 was an offline test only. Lightning and Arkade are missing from the independent wallet.

## Public MCP links in owner chat

The assistant checks for a dedicated wallet, Auto Router or Treg intent first. A full typed request or a standalone wallet link is required to start pairing. A mention, quoted request, definition or negation is not consent. An acknowledgement can poll an existing request but cannot start one. The last completed wallet turn can supply the subject of “connect it” or “done”. Unrelated turns and a chat reset end this context.

For other public endpoints, [the link handler](../emin/tool_links.py) discovers tools, stores the endpoint and compatible names in local events, and checks them again before reuse. A single eligible zero-input read can run on receipt of the link. One-input reads use an explicit query or the immediate short answer to a public topic question. No chat history is attached. Public topics are limited to four short words. Incoming messages and replies still have normal owner chat retention. The local model history excludes marked wallet and MCP exchanges.

[The client](../emin/remote_mcp.py) supports anonymous HTTPS on port 443 with JSON or simple SSE. It checks the resolved addresses and pins the connection, rejects private networks and redirects, and keeps the dedicated payment and legacy domains out of this generic path. Only a live schema with a read-only declaration, no destructive hint and no advertised fee can be called. Tool descriptions do not instruct the model. The server controls its own behavior. Use only services you trust.

## Loopback chat

[`scripts.probe`](../scripts/probe.py) binds to 127.0.0.1 on port 18790. `GET /ready` reports status and the Git revision at startup. `POST /chat` requires a bearer token and one JSON field, `text` (1–4096 characters, 32 KiB request limit). Each response contains the ordered text bubbles in `replies`. Requests run serially. A timeout may occur after a write, so check the result before retrying.

The probe reads the local model settings, selected feature switches and response style from the profile. A separate locked home under `~/.local/state/emin-probe` holds one synthetic owner, its SQLite queue, notes and Inbox. It exercises the message bridge, a second E5 board and the same local chat model, with delivery captured in memory. It does not connect to WhatsApp, listen for voice, run a reminder scheduler, delegate or load wallet credentials. This tests the installed code and model independently of the personal conversation. The extra E5 instance consumes memory and model calls compete with real traffic. Keep the listener private and use one tester at a time.

## How the assistant answers a setup question

[Follow a WhatsApp message through the agent](SETUP.md#one-message-on-the-pi). The local assistant shares one E5 vector across two small classifiers for capability and setup questions. [Current settings](../emin/profile.py) and [the service directory](../emin/links.py) supply evidence. If someone asks what a known service does, use its public description. If they ask to test it, check the connection state. The WhatsApp prompt and personal memory need no architecture manual. The [worker catalog](../emin/catalog.py) offers one known operation for an exact query and asks which service to use for ambiguous names.

## One choice per capability

[![Available and proposed ways to run each module](modules.svg)](ASSISTANT-MAP.md#where-each-module-runs)

Location belongs to each capability. A device needs only the coordinator, a local input and local inference for a basic disconnected chat. A connected device can omit local generation and use Auto. Other agents should be able to call individual capabilities through the same small input and output contract. The wallet signs paid requests outside the model.

**Design rule for both paths.** Resolve one destination before execution. Keep the chosen store explicit. If the device loses connectivity, never repeat an uncertain remote write locally. Reconcile the receipt first. Keep synchronization a separate owner choice. An owner who enabled local voice has not authorized uploading a recording.

[Current interfaces and missing equivalents](ASSISTANT-MAP.md#where-each-module-runs) · [Exact model names](DECISIONS.md#exact-models)

## Offline components

[Local and hosted diagrams, switches and launch commands](LOCAL-TOOLS.md) · [Source map](ASSISTANT-MAP.md) · [Results](WORKBOOK.md#local-capabilities)

The owner bridge asks the existing loopback E5 service for the topic of an active WhatsApp chat job by ID. The seven-label classifier selects public feature descriptions. A supplied name prompts a clarification only after a tool conversation. An uncertain pair of questions can use an enabled feature description for the first part and one chat turn for the second. A failed request falls through to ordinary chat. The original stays in the journal. The separate Inbox classifier continues proposing labels. Teach affects the Inbox alone.

The [location filter](../emin/features.py) limits which paths already configured clients can use. Local owner requests stay local. Hosted memory still requires explicit hosted memory mode. Hosted schedules use the hub task API. Each request has one destination. [Examples](LOCAL-TOOLS.md#pick-what-runs)

The trusted CLI and MCP stdio processes share one adapter. They can run without chat inference. Only enabled groups are exposed. No network listener is created by the adapter. Owner-scoped hosted tools and Auto stay on the existing x402 path. The optional [Treg catalog](LOCAL-TOOLS.md#treg-discovery) reports account requirements, trial allowances, usage estimates and wallet minimums. Only the exact `treg quote web search` query can submit a fixed public sample after confirming an active x402 listing. The catalog validates the HTTP 402 header against the fixed URL and Base USDC asset, checks the amount against the response body and returns only the sample name and prices. It never follows redirects, opens a wallet or creates executable Treg offers.

## Rehearsal boundary

[Decision flow, hard-coded rules and trainable parts](DECISIONS.md) · [Source index by component](ASSISTANT-MAP.md#which-part-does-what)

[Assistant tests](ASSISTANT-TESTS.md) exercise the bridge, Inbox, OptMem, reminders and local generation in a separate temporary home per conversation. The outbox goes to a list. Directory checks reuse the bundled service descriptions. Public probes run separately.

Only the test runner defines the experimental lookup adapter. For a single question, compare E5 similarity to notes, reviewed work, reminders and ordinary chat. Require 0.85 and a 0.02 lead. For notes, scan the last ten candidate lines newest first and require a second 0.85 match. Inbox supplies one reviewed task and reminders supply one next item. The experiment adds at most one record to the local model call. It can mistake a general question for permission to read. [Fresh challenge results](ASSISTANT-RESULTS.md#fresh-challenge-after-tuning) block activation.

## Runtime

[Connection map](ASSISTANT-MAP.md) · A reset records the last job ID. The bridge checks that boundary before queueing chat results and again before claiming unsent bubbles. A nullable outgoing.chat_job is added on startup. Existing untagged rows cannot be assigned reliably. Drain the old outbox before upgrading. A message already handed to the network cannot be recalled. Scheduled reminders and work reports keep their own lifetimes.

The [daily preset](DAILY.md) separates time from conversation. The poller queues only owner-timed morning and evening messages. At intake the bridge associates a long gap with one incoming message. The local assistant reads the [reflection preset](../emin/skills/reflection/SKILL.md) and adds bounded context to that reply. No timer for silence, extra model turn or remote service.

[Assistant map and draft workflow](ASSISTANT-MAP.md)

Typed owner draft requests reuse the local queue. The loopback model gets only the source and editing instruction with a 384-token limit. No action tools or remote fallback. Stop is required for completion. A private notice replaces automatic delivery of the body. The latest completed, delivered draft in this conversation is readable on request. A later failed or pending draft blocks replay of its predecessor through the draft shortcut. The existing local model slot is shared, so long drafts may still delay chat.

[Local link checks](../emin/links.py) run inside the local assistant before generation. A standalone domain, recognized name in a tool question or short link request checks the bundled [directory](../emin/services.json) and configured URLs. The default directory is a snapshot of the [public catalog](https://paymentrequired.com/tools.json) plus the hub and links to treg and Circle. The offline discovery adapter exposes only this static snapshot, never private configuration. A small vocabulary selects directory reads and the local profile explains which operations are possible. Match only exact hosts and supported paths. Unknown matches give no evidence of service availability. No URL fetch, credentials, install, account connection or payment. A tool-link event records the matching key or an empty value. Only the immediately preceding completed chat in this session can provide a follow-up match. The catalog answers what a service does. A name alone cannot install it, claim an account or authorize a call. Hosted worker discovery is independent.

In the session design the wallet is the root of tool and skill discovery. Discovery starts inside the wallet tool itself — balance, receive, discover, pay, history — and without a wallet the agent has no tools beyond a local model or an inference key. The agent then discovers and buys tools on its own, from its own catalog and from outside it (a marketplace such as Circle, or Stripe MPP). Everything is paid and extremely cheap. Discovery stays implemented independently; the wallet is the route that reaches it.

The owner bridge matches standalone [read requests](../emin/whatsapp.py) after sender and duplicate checks. Local speech uses the same function after transcription. A note question queues the existing OptMem recall job. A list question reads the owner’s pending reminders or up to eight open tasks. The Inbox uses the local adapter’s reviewed criterion and labels remaining proposals. A missing board has its own response. These replies stay outside the generator history. Questions about capability use the feature description instead. A direct recap can join the recent voice topics when all completed replies in the four-event window have one. It is scoped to this conversation and does not search a full day. Otherwise the model handles the request.

When previews are enabled the local assistant requests a topic, answer and language from llama.cpp in the same 96-token voice turn. The transcript stays in the job. Recent history includes excerpts of the input and answer. The full answer shortcut reads the answer alone. No typed phrase replays a transcript directly. The bridge renders the topic as an editable question, rechecks visibility at delivery preparation and counts it toward the four bubbles. A plain response can stand alone. Broken structured output asks for a retry without exposing JSON. Confirm the configured server supports JSON Schema before switching builds.

WhatsApp shapes the reply in two places. The CEA asks for a brief answer and project managers lead with the result and blockers. After the result enters the journal, the bridge pages local, hosted and worker answers at sentence boundaries where possible. It wraps ordinary text at 120 characters, allowing a single chat thought up to 140 so a final word can stay with its sentence. Long links stay intact. Assistant chat pages have three slots for the answer. Voice can prepend one gist. Other reports retain four slots. A cursor points back to the journal. No rewrite call, extra payment or model-generated summary is needed. Stats, explicit commands, notes, approval links and alerts can exceed the ordinary text width. The plain text renderer preserves ordinary list hyphens and URLs. An explicit full-text request reads the stored answer with original formatting. A new chat clears paging cursors. A generation cutoff is separate from paging.

For WhatsApp work, the existing final PMA turn replaces assignment instructions with a short reporting request. The user request and worker results stay in the turn. Reports over 4,000 characters contribute their beginning and end with an explicit gap. A fact in the middle can still be missed. The worker event stays in the journal subject to its storage limit. The chat page uses the final answer. `/more` cannot recover omitted evidence or a generation cutoff. Summaries never automatically become personal OptMem facts. Report URLs must occur verbatim in the supplied worker text. This comparison does not authenticate the worker’s sources. First-party owner approval events travel separately.

When a worker first searches the hub, the catalog intersects local operations with the names in `/tools.json`. Keep local URLs and hints. Failed discovery hides those operations for this worker. Direct calls and optional external discovery remain separate. Keep the legacy private mailbox, browser session and vault in owner tooling. Gmail via the hub remains a separate connector.

In the [Pi assistant trial](PI-ASSISTANT.md) a separate loopback service follows a SQLite cursor. It reads only new WhatsApp conversation jobs. Local multilingual E5 encodes each clause and a small ridge classifier estimates the intent. The board stores proposed items and explicit corrections. These have no execution path. Auto still owns model selection. The Inbox runs independently. The CEA receives the entire current message immediately, even when the classifier is late, offline, or labels a question as work. The board logs its own sort result. That measurement may arrive after the chat reply. Neither classifier output nor a caption can authorize work.

Only a known owner can send an image. The bridge never fetches image bytes. In the local trial a caption is saved as chat, bypasses command parsing, and gets a plain explanation of the limitation. A typed follow-up can refer to recent caption text. This prevents a text-only model from improvising a visual description in the initial reply. Voice notes still enter as chat. Notes longer than one minute get a request to split them.


In assistant mode WhatsApp delivers up to three answer bubbles, plus an optional voice gist. It appends optional measurements after generation so they never enter the prompt. Typed note commands call local OptMem. The application records feedback against a delivered chat job. Feedback is separate from the Teach labels. No remote analytics service is involved.

The [Inbox preview](INBOX.md) is isolated from the job store. The trial page sends one message to local rules and displays editable suggestions. A separate CLI compares a loopback model on synthetic input without tools. The agent represents owner intent and priority. Auto owns difficulty and model selection. This preview has no handoff to Auto or the workers.

Voice uses the local Whisper CLI by default. A configured voice_url sends only normalized audio and a fixed transcription prompt to a loopback audio server. The audio path has no signing key, actions or remote fallback. The CEA rejects unexpected arguments on pause, resume and stop.

The Pi keeps the owner inbox, revisions and spending key. A hosted scheduler can run during Pi downtime. Its task events are polled on demand. The CEA and workers use one payer address. Safe v2 pairing encrypts one domain-separated device key to an ephemeral Pi key. The device signs a proof for a specific authorization and verifies the remote signature before completing the 2-of-4 SafeMessage. Legacy 32-byte test files still operate as single-key accounts. No other credential domain is used for pairing.

When `cea_model` is `local`, the same chat loop uses SOUL and recent messages but offers no actions. Only the validated loopback URL and model ID are used. Work pauses and local errors never route to Auto. Tool-free local chat retains nonempty partial text. The terminal allows 512 tokens. Ordinary local WhatsApp text and voice use the packaged WHATSAPP.md or owner override and allow 96 generated tokens. Input and tool budgets stay independent. Hosted responses and local tool calls still require complete results.

The owner command `/new` records a chat boundary in the existing event journal, in the inbound transaction for WhatsApp. Subsequent chat prompts exclude older job IDs, including replies that finish late. The chat log remains available and previous jobs can still finish. Active work, notes and reminders have independent lifetimes.

An exact configured tool name resolves locally to one offer without a directory request. Keyword search still returns up to three candidates. Ordinary tool results go back to the model. The model tool paths reject Vault and Browser operations and their service hosts before making a purchase. Directory search omits these hosts. The owner terminal can still call them directly; the private browser rehearsal handles login inside the test driver only.

The optional scenario script uses packaged settings, a fresh directory and the real chat loop. A loopback model replaces the payment path. Only the fixed handoff case runs the project and worker loops, with paid discovery and external tools disabled. The test server runs separately from the agent and is never started by the service.

In hosted mode the first greeting has no tools. Subsequent CEA turns include up to four short recent messages, up to four active job summaries and on-demand memory. A free inference timeout can enqueue a tool-free local draft outside the CEA queue. WhatsApp voice notes have a separate durable SQLite queue. Hosted profiles return transcripts for review. Local profiles check for direct reads and otherwise submit the transcript as chat without command parsing.

## Python preview · separate entry point

The client and service load partial settings over packaged defaults. The service validates its configuration before recovering interrupted jobs. A nonblocking check of the runner lock distinguishes a stopped worker from a queue with a running owner. Model discovery for explicit local questions is restricted to the configured loopback server.

The [new runtime](EMIN.md) keeps the owner inbox independent of background inference. A single process holds the scheduler lock. SQLite stores accepted messages, job revisions, deadlines, payment reservations and progress. The terminal and WhatsApp poller are separate clients. Neither waits for a worker. The owner can control a job during a model outage.

The chat prompt asks for a short dispatch rather than a full plan. The project manager’s first turn must assign the task; the second checks the worker output. No assignment means a pause, not a fabricated completion or an automatic paid retry.

The WhatsApp bridge uses the calendar’s `following` interval calculation in its existing sender loop. Unlike calendar work, `/remind` creates no model job. Inbound deduplication and schedule creation share a SQLite transaction. Each due occurrence consumes one repeat and records its outbox ID atomically. The sender checks the pinned owner again and schedules the next interval from dispatch so downtime cannot cause a burst. Hosted task events remain pull-only.

```mermaid
flowchart TD
    User["CLI or private WhatsApp"] <--> Store["SQLite inbox and events"]
    Store --> Local["Explicit /local · one text request"]
    Store <--> CEA["CEA · Auto or local-only chat"]
    CEA --> PMA["PMA · optional project"]
    PMA --> EWA["EWA · fresh assignment"]
    EWA --> Store
    PMA --> Store
    PMA --> Pay["CEA wallet · x402"]
    EWA --> Pay
    CEA --> Pay
    Pay --> Services["Configured inference and tools"]
```

Local requests have one independent runner slot alongside one CEA and two project slots. The local model sees only the submitted question. It cannot call tools, sign payments or forward the question to Auto. The normal revision check discards its result after a stop. The model server may continue computing until its request finishes.

The default Auto profile calls the anonymous starter route while unpaired or when a payment is unresolved. For a paired wallet, the agent requests a quote and checks Base USDC against that exact amount before signing. If the balance is insufficient or the RPC fails, only inference falls back to free chat. After signing, the agent checks the job revision, deadline and call budget before sending. Failure at this step releases the reservation. An ambiguous signed request stays held for reconciliation. No tool is replayed. The starter transport ignores credentials and payment configuration.

One-offs use the inbox. Named projects add continuity without another process. Managers fan out to bounded workers, review their results and return a report. Reports go directly to the owner's channel. The CEA can read recent job state. Each actor has a stable name for attribution. All paid calls draw from the same dedicated wallet. A separate Python loop lets this design control revision changes and payment replay without maintaining a patch to Mote's full agent loop.

The numbered sections below cover the original Node implementation only.

**How to read this.** Sections 0–5 describe behavior verifiable in this repository's code and tests. Sections 6–7 record deployment and benchmark history that was not re-verified in the current session; treat them as provenance, not current proof. [`README.md`](../README.md) is the short current-truth summary.

## 0. Target Operating Model

The target is one master brain with durable project orchestrators, parallel workers, and master-owned jobs. The tree below separates existing infrastructure from planned recall and session-lifecycle work.

![Target architecture](target-tree.svg)

Diagram source: [`target-tree.mmd`](target-tree.mmd). The committed SVG renders without Mermaid support.

The master and project orchestrators are the only shared-memory writers. Workers and scheduled jobs remain read-only. External MCP tools are deferred and master-only by default; no service is configured yet. The next implementation is unified recall, followed by repository handoffs and weekly master reset. Three jobs move first: daily blog, mention watch, and provider-credit checks. The delivery plan is no longer in the README; the MVP and the missing steps are in the [README](../README.md#what-is-missing-for-the-mvp).

The proposed deployment path is a self-hosted GitHub runner on the VPS: pushes to `main` run tests and deploy without weakening card-only SSH or opening an inbound webhook. This is not installed or approved yet.

## 1. System Overview (`agent.emin.de` / `178.105.82.203`)

**agent-emin-de** is a self-hosting multi-agent daemon (`@earendil-works/pi-durable@1.5.2`). The primary domain is `agent.emin.de`; `code.emin.de` remains a legacy alias. It is **CLI-only**: there is no browser chat, passkey login, image upload, built-in wallet, x402 tool store, `swarm-web` service, Caddy site, or Click-to-Sign bridge. Model choice belongs to the auto router, not to this daemon.

- **Zero bearer tokens, zero daemon TCP ports:** `swarmd` listens only on a `0600` Unix domain socket (`/home/swarm/.pi-durable/swarm.sock`). The `swarm` CLI and the stdio MCP adapter reach it over that socket.
- **Hardware-only SSH:** `sshd` accepts **only** `sk-ecdsa-sha2-nistp256@openssh.com` (`id_nuri_pcsc_sk_backup`); the private key never leaves the physical Nuri card. SSH is the only remote transport.
- **Prompt & skill discipline (`613` bytes in `config/APPEND_SYSTEM.md`, `~153` tokens):** every role (`lead`, `planner`, `coder`, `reviewer`, `support`, `social`, `watcher`, `btw`) enforces the exact `V12` slim skeleton prompt floor (`config/APPEND_SYSTEM.md`) with `enableSkills: false` (`0` skill-leak tokens). Skill playbooks are an explicit, per-conversation pin, never a global dump.
- **One model:** every role uses the single `auto` model on `https://auto.paymentrequired.com/v1`; see section 2.

## 1.1 Durable Multi-Orchestration Control Plane

`SwarmDoc.orchestrations` maps stable orchestration IDs to named Lead conversations. `General` maps to the existing root conversation for backwards compatibility. Every worker carries `orchestrationId`; workers spawned by a named Lead inherit it, while existing workers default to `General`.

A CLI- or socket-created worker has a durable goal, role, mode, conversation, enabled flag, run counter, and schedule. One-shot workers run immediately and remain manually triggerable through the `swarm` CLI or `POST /orchestration-worker`. Recurring workers own a registered `swarm.forever_work` task. Its `tick` commits run metadata, submits bounded work to the same conversation, then `sleepUntil` the next interval. The harness—not a JavaScript `setInterval`—owns recovery after restart. Busy workers record `skipped_overlap`; paused workers retain their durable task but receive no submissions. This avoids token-burning infinite loops and unbounded queued submissions. Creation is capped at 50 named orchestrations as an organizational boundary, but workers have no software count cap. Finished workers remain archived history and never block creation; practical concurrency is bounded by VPS memory, provider quotas, and spend.

While General is busy, a normal non-steering Lead prompt atomically creates an independent parallel-inbox worker and routes its result back to General. `swarm steer <workerId> "..."` (or `POST /chat` with `steer: true`) explicitly steers the active turn instead. Role/mode/interval/goal validation is model-free in `src/orchestrations.mjs`. All control paths — the CLI, the MCP adapter, and any local script — call the same `0600` Unix socket; there is no HTTP web tier in between.

Watchers distinguish the latest poll (`lastAction`, including `idle_empty`) from the last real event outcome (`lastEventAction`), so an empty follow-up tick cannot erase successful triage evidence. Worker shell commands and the hard test gate clear inherited `NODE_TEST_CONTEXT`, ensuring nested `node --test` invocations execute rather than skip.

## 1.2 agent-emin-de MCP Adapter (`src/swarm-mcp.mjs`)

**agent-emin-de** names the whole system; **Emin Orchestrator** names the General Lead. Registering the stdio adapter as `agent-emin-de` keeps these control calls distinct from Kimi's own local sessions and background agents.

```text
Kimi Code/Desktop
  └─ local stdio MCP
       └─ system ssh alias (SWARM_MCP_SSH_HOST, default swarm-host)
            └─ remote curl --unix-socket (SWARM_MCP_SOCKET, default /home/swarm/.pi-durable/swarm.sock)
                 └─ existing Pi Durable daemon
```

The adapter reuses the exact socket contract used by the `swarm` CLI: `GET /status`, `/orchestrations`, `/workers`, `/transcript`, and `/memory/*` for status, live activity, live CoT, and OptMem; `POST /chat` for prompts and steering. It keeps no duplicate control plane or daemon state. Prompt submission is always nonblocking (`wait: false`), steering uses `steer: true` and `wait: false`, and clients poll with `swarm_read`. Requests are serialized per bridge to reuse one cold SSH/smartcard connection instead of triggering parallel signing flows.

The socket remains `0600`; MCP adds no daemon or public TCP port, bearer token, or approval layer. Existing SSH access and prompt-as-authorization remain the security boundary. `orchestration:general` resolves to the General Lead. Cancellation skips aborted queued requests and terminates active request process groups; final tool results are bounded to 4 MiB.

**Scope:** this section describes the MCP **server** adapter. The daemon's separate MCP client bridge is below; neither component implies the other.

## 1.3 Deferred MCP Client Bridge (`src/mcp-client.mjs`)

The daemon reads an optional server array from `<dataDir>/mcp.json` or `SWARM_MCP_SERVERS`. HTTP entries use `StreamableHTTPClientTransport`; stdio entries use `StdioClientTransport`. Each remote tool becomes a namespaced pi-durable tool with its original input schema, `deferred: true`, and `replay: "unsafe"` because external calls may mutate state or cost money.

Only roles named by a server's optional `roles` array receive those tools; the default is `["lead"]`, keeping wallet-style services master-only. Roles with at least one MCP tool also receive the built-in `tool_search`. Remote schemas stay out of prompts until the model searches for them. Calls return bounded text, failures are isolated per server, and daemon shutdown closes all clients and transports. No services are configured by default, and this bridge adds no payment policy or paid calls.

## 2. Auto Router (`src/models.mjs`)

The daemon registers exactly one model, `auto`, on `https://auto.paymentrequired.com/v1`, configured by `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `OPENAI_MODEL`. The router picks the model and the effort for every request.

- **No catalog:** the auto endpoint exposes no `/v1/models` for this credential, so `src/models.mjs` holds one static model (`contextWindow` 262,144, `maxTokens` 32,768) and no refresh.
- **No decision in the harness:** no per-role model table, no thinking levels (`ROLE_THINKING` is `off` everywhere), no worker model override, no failover chain, no cooldown state.
- **No reasoning parameters:** the model spec sets `reasoning: false`, so pi-ai sends no effort field and the router decides. Streamed `reasoning_content` is still parsed and replayed.
- **Verified live:** a real turn against the auto endpoint returned `status: done` with the requested text; the response reports the concrete model the router chose.

## 3. Deterministic Zero-LLM Control Plane (`src/commands.mjs`)

Operational slash commands are intercepted at the top of `daemon.chat()` **before** any model call (`llmCalls: 0`). They work even when the router is offline:

- `/help` — Command reference
- `/status` — Lead model, context usage, token/USD ledger, active tasks, pending drafts, cron watchers
- `/workers` — Authoritative worker roster (running first, role, model, phase, turns)
- `/hooks` — Registered lifecycle hooks with live counters

`/credits` and `/model` were removed with the catalog.

## 4. Lifecycle Hook Registry (`src/hooks.mjs`)

Hooks live outside `src/daemon.mjs` behind explicit manifests (`id`, `description`, `priority`, `events`, `enabled`) and are wired into `pi-durable`'s `ToolTask` and `GenerationTask`. A throwing `beforeTool` hook still blocks its own call, and observers stay isolated.

- **One built-in:** `optmem-lead-only-guard` blocks `memory_note` for every role except `lead` and named `orchestrator` sessions, so workers and scheduled jobs stay read-only for shared memory.
- **Removed by request:** read-only role blocking, destructive-bash blocking, subagent deploy blocking, draft-only outbound blocking, the coder test gate, and the Lead auto-backup gate. Agents may delete, force-push, deploy, and send freely.
- **Extensible:** custom hooks can be passed via `openSwarmDaemon({ hooks: [...] })` and inspected with `/hooks` or `GET /hooks`.

## 5. Unix Socket and Direct Nuri-card SSH

The deployment has no browser surface and no local signing helper. Operators authenticate with the Nuri FIDO2 card directly, then use the `swarm` CLI over SSH.

```text
Operator terminal
  └─ ssh (sk-ecdsa-sha2-nistp256@openssh.com, PC/SC security key)
       └─ VPS / Docker host sshd (config/sshd_config)
            └─ `swarm` CLI -> 0600 Unix socket
                 └─ swarmd (no TCP listener)
```

- **Socket only:** `startUnixSocketServer()` removes any stale socket, binds the path, and `chmod`s it to `0600`. The daemon opens no HTTP or TCP port and accepts no bearer token. `GET /healthz`, `/status`, `/workers`, `/orchestrations`, `/skills`, `/hooks`, `/memory/*`, and `/transcript` are reachable only through that file.
- **Hardware-only SSH (`config/sshd_config`):** password and keyboard-interactive auth are off, `AuthenticationMethods publickey`, `PubkeyAcceptedAlgorithms sk-ecdsa-sha2-nistp256@openssh.com`, root login off, `AllowUsers agent`, agent forwarding off, and only local TCP forwarding is allowed.
- **Nuri keys only (`scripts/init.sh`):** initialization seeds the three Nuri public keys (`id_nuri_card_57274221`, `id_nuri_pcsc_sk_backup`, `id_nuri_pcsc_sk_v2`) and refuses to start with no key. It has no file-key fallback.
- **PC/SC SecurityKey provider:** `ops/ssh-pcsc-sk-provider.c` bridges OpenSSH's security-key signing to the ACR39U reader. The Nuri private key never leaves the card, so the VPS and laptop need no exported Nuri key.
- **Docker smoke path (`test/smoke.sh`):** `NURI_PCSC_PROTOCOL=T0`, the Nuri key handle, `SecurityKeyProvider=<built provider>.so`, `IdentityAgent=none`, `IdentitiesOnly=yes`, `BatchMode=yes`, a dedicated known-hosts file, and `agent@127.0.0.1:2222`.
- **No Click-to-Sign bridge:** the former `127.0.0.1:4199` helper, its launchd service, the VPS helper (`src/vps-ssh-sk-helper.mjs`), and the browser approval endpoint are deleted. Nothing in the daemon can request a signature through a web page.

Remote VPS hosts use the same direct card model through their SSH alias. There is no `ControlPersist` guarantee in this repository; configure multiplexing locally if desired.

## 6. VPS-First Self-Improvement + Append-Only GitHub Backup

*Deployment history. The paths, service names, and deploy-key setup below were not re-verified in the current session. The repository tracks `.github/workflows/agent-checks.yml`, which runs the offline Python and npm suites on push and pull request; no workflow deploys, so merging `main` does not update the VPS.*

`/opt/agent-emin-de` must remain writable by the `swarm` service account for `git pull`, dependency installation, and deploy checks. The daemon has no browser assets; `src/markdown.mjs` is gone. `jsdom` remains listed only for the historical UI benchmark adapters in `src/harness-bench.mjs`, not for `swarmd`.

- Live repo on VPS: `/opt/agent-emin-de` (pushing via single-repo deploy key to `eminogrande/agent-emin-de`).
- **No push-event deployment:** the tracked `Agent checks` workflow runs tests only; no repository webhook or workflow deploys. Pushing or merging GitHub `main` does not itself update the VPS.
- **GitHub `main` → VPS:** run `sudo /usr/local/bin/swarm-ctl pull` on the VPS. This is separate from Lead's self-update flow.
- **VPS General Lead self-update:** General Lead already owns `agent.emin.de` at `/opt/agent-emin-de`. The deterministic `lead-auto-backup-gate` (`onYield` hook in `src/hooks.mjs` / `src/daemon.mjs`) runs `sudo /usr/local/bin/swarm-ctl apply` whenever `lead` leaves modified files there, which:
  1. Runs `node --check` on `src/*.mjs` plus OptMem and MCP client tests (feeding errors back to the agent if anything fails).
  2. Blocks secrets (`.env`, `.sqlite`, `.pem`, `.key`, `authorized_keys`).
  3. Commits and pushes to `origin/main` (append-only; force-push blocked by `destructive-bash-guard`, rollbacks use `git revert`).
  4. Installs `ops/swarmd.service` and schedules a clean `swarmd` restart in the background, coalescing parallel applies through a lock file and pidfile.
- **Health:** `swarm-ctl` calls `/healthz` through the Unix socket after a restart. It does not probe a public HTTP endpoint, because none exists.

## 7. External Harbor Benchmark Isolation

*Historical receipt. The commit, rewards, and host details below were not re-verified in the current session.*

**WHY:** self-authored episodes can overfit the home repository. Terminal-Bench 2.1 supplies established containerized tasks and independent verifiers, while `bench/harbor-emin/` measures the real `openSwarmDaemon()` rather than Pi CLI or a substitute agent loop.

```text
Harbor on 178.105.82.203
  └─ BaseInstalledAgent (agent_emin_de.py)
       ├─ official Node 22 + pinned source.tar upload
       ├─ driver.mjs -> real openSwarmDaemon()
       ├─ fresh durable data + verifier-visible /app workspace
       ├─ model credentials forwarded by allowlist only
       └─ Harbor verifier + structured outcome receipt
```

The baseline is source commit `77addff`. The task container downloads no repository and needs no GitHub credential. `SWARM_SELF_REPO=/nonexistent-harbor` disables live self-deployment, and production OptMem/durable history is never mounted. Harbor is authoritative for task reward; the driver's `outcome.ok` reports infrastructure completion only after the original Lead submission is `done`, all workers are settled, and no activity remains. Nonzero driver outcomes are recorded before the adapter raises the execution error.

The first smoke uses `terminal-bench/write-compressor` with an explicitly extended timeout, so it is a compatibility run rather than a standard-timeout leaderboard comparison. The official environment baseline passed five oracle tasks with mean reward `1.000` and zero exceptions before any Emin model trial.
