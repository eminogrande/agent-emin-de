# How the assistant works

[Pi status](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md) records what is installed. A merged change still needs to reach the Pi. Keep this map, the README and the changelog together when a connection changes.

[Setup flowchart](SETUP.md) · [What learns and what is hard-coded](DECISIONS.md) · [What is editable, automatic or enforced](PI-ASSISTANT.md#where-behavior-lives)

## Where each module runs

![Each capability has a local path and a hosted path with an availability label](modules.svg)

**Read across each row.** The two columns are choices for a single capability. The picture shows a target design with current availability badges. Pi 014 means the component was present in the [reported installation](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md). Hub means the service advertised operations. A quote alone confirms a price. In code marks work still to verify on the device.

| Choice | Example | Effect |
| --- | --- | --- |
| Off | Voice disabled | No transcription. Text still works. |
| Local | OptMem on the Pi | A local client can read a note with no wallet or internet. |
| Hosted | Chat via Auto | A connected device can omit the local chat model. Paid inference uses the wallet. |
| Both | Scheduler here and online | Pick one scheduler for a given job. Never create the same reminder twice. |

The [switches](LOCAL-TOOLS.md#pick-what-runs) support four locations for memory, scheduling and discovery. The others keep their existing choices. The local adapter shares a checkout and owner home. E5, the two classifiers and the Inbox still share code. Voice recognition works locally after the audio arrives. A local reminder can become due offline, while WhatsApp delivery needs connectivity. Hosted scheduled tasks have a separate job store and require polling.

A lightweight setup could use hosted chat, local notes and local speech with Inbox disabled. A fully disconnected setup needs local input and a local chat model. A plain chat can run with every optional tool off. On the hosted side the target is wallet-gated execution via x402. Public menus and provider authorization are separate. There is no implicit upload, shared history or automatic synchronization.

[Exact model names](DECISIONS.md#exact-models) · [Run one module](LOCAL-TOOLS.md#use-a-trusted-local-client) · [Parity backlog](https://github.com/eminogrande/agent-emin-de/issues/22)

## Which part does what?

Select any component name below for its source in the agent. For remote services the link opens the client code or directory entry. [Decision flow and modularity](DECISIONS.md#what-is-modular-today) · [Hosted tools](https://github.com/nuri-com/paymentrequired-tools) · [Auto](https://github.com/eminogrande/router/tree/paymentrequired)

[Edit a conversation](../scripts/assistant-cases.json) · [See actual answers](ASSISTANT-RESULTS.md) · [Test guide](ASSISTANT-TESTS.md) · [Independent MCP servers, issue 22](https://github.com/eminogrande/agent-emin-de/issues/22)

[Run a local group, switches and deployment](LOCAL-TOOLS.md) · [New evidence](WORKBOOK.md#local-capabilities)

### Local pieces

| Piece | Job | Boundary on Pi 014 |
| --- | --- | --- |
| [📨 WhatsApp](../emin/whatsapp.py#L426) | Owner messages and replies | Needs a connection for delivery. Photos supply captions only. |
| [🍓 Pi bridge](../emin/whatsapp.py#L88) | Routes text and transcribed speech into local queues | Typed owner controls can bypass generation. |
| [🎙️ Voice](../emin/voice.py#L105) | LiquidAI LFM3 Audio 2B Q4_K_M with its matching projector | Local speech to text. The new lab starts with the transcript. |
| [🧑‍💼 CEA](../emin/agents.py#L313) | Coordinates conversations and follow-ups | Local mode, no autonomous tool calls. |
| [💬 Chat](../emin/agents.py#L137) | AtomicChat LFM3-1.7B Uncensored AD Q4_K_M, thinking off | Generates short answers. It cannot inspect a database by itself. |
| [📓 Journal](../emin/store.py#L27) | Stores jobs, answers and recent context | A new chat hides past conversation from normal replies. |
| [✍️ Style](../emin/WHATSAPP.md) | WHATSAPP.md and VOICE.md | Editable wording. The bridge limits bubbles. |
| [🧭 E5](../scripts/intent.py#L45) | Xenova/multilingual-e5-small, quantized ONNX, turns similar text into nearby vectors | A small classifier labels each part. Teach updates the classifier using up to 256 corrections. Splitting and initial priority still use rules. |
| [🧮 Decisions](../scripts/decisions.py) | Scores capability questions and language using the same E5 | Includes account names, setup questions and follow-ups. [Editable facts](../emin/capabilities.json) reflect [switches](../emin/features.py). |
| [🔌 Local adapter](../emin/offline.py) | Ten operations across seven groups, CLI or MCP stdio | Pi 014 tested eight. This revision adds directory lookup and opt-in setup inspection. |
| [🗺️ Setup](../emin/profile.py) | Describe the active profile without copying private settings | [Check a trusted client](SETUP.md#edit-a-single-part) with `--only status`. |
| [📥 Inbox](../scripts/assistant.py#L13) | Stores suggestions and reviewed tasks in SQLite | “Show my inbox” reads the list. A suggestion never starts work. |
| [🧠 OptMem](../src/memo#L654) | Stores explicit personal notes using [memo](../src/memo) | “Remember this: …” and “Recall: …” by text survive a reset. Ordinary chat has no general lookup. |
| [⏰ Reminders](../emin/whatsapp.py#L66) | Schedules owner messages locally | Typed requests, independent of the chat model. |
| [📅 Scheduled tasks](../emin/checkins.py#L201) | Runs recurring work | Local check-ins use the owner’s clock when enabled. Hosted task operations are separate. |
| [🪞 Reflection](../emin/skills/reflection/SKILL.md) | Reads a reviewed task or saved plan in a limited context | The return prompt requires a new message after the gap. Silence alone sends nothing. |
| [📝 Drafts](../emin/agents.py#L577) | Writes from supplied text locally | A typed request produces a private draft. Publishing is separate. |

### Connections and services

The [last Pi report](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md) shows no owner time zone configured. Morning and evening check-ins are off. The Pi has no paired wallet and no callable tools in the reported model profile. The [directory in PR 20](../emin/services.json) recognizes 16 addresses locally. The network results below are independent developer probes on 13 December. “Listed” means the server returned operation names. A price means an unsigned request reached a payment challenge. Neither proves a completed operation.

| Piece | Job | Probe or missing step |
| --- | --- | --- |
| [🧰 Discovery](../emin/links.py#L22) | Identify a service and describe it | Link and follow-up tested for every directory entry. No install. |
| [👛 Wallet](../emin/pair.py#L44) | Pair an owner account and fund calls | Listed. Registration page loaded. No Pi pairing. The [session key design](ARCHITECTURE.md#wallet-key-derivation-and-co-signing-session-design) is not implemented. |
| [🔏 Signer](../emin/pay.py#L87) | Review and sign outside the model | Recognized link. No signing test. |
| [🔀 Auto](../emin/agents.py#L120) | Select remote inference | Sponsorship is paused. Paid quoted 0.001 USDC. No completion. |
| [🎛️ Router](../emin/services.json#L6) | Model and job operations on router.paymentrequired.com | Listed separately from Auto. |
| [🧩 Tools hub](../emin/catalog.py#L26) | Expose shared HTTP and MCP operations | 11 operations including hosted tasks, memory and GitHub review. |
| [🗃️ Hosted memory](../emin/agents.py#L290) | Notes keyed by paying wallet | Recall quoted 0.001 USDC. Separate from local OptMem. |
| [🗂️ Managers](../emin/agents.py#L506) | Split a project and track results | Delegation off. |
| [🛠️ Workers](../emin/agents.py#L532) | Execute scoped jobs, optionally in Orbs | No Pi dispatch in this run. |
| [📧 Gmail](../emin/catalog.py#L33) | Connect an authorized mailbox | Missing from the live menu. Wallet mail is separate. |
| [🐙 GitHub](../emin/catalog.py#L31) | Review a public file | Hub lists github.review. [First real blog test](https://github.com/eminogrande/agent-emin-de/issues/21) pending. |
| [🌐 Browser](../emin/catalog.py#L18) | Reuse a browser session | Open quoted 0.01 USDC. |
| [🔐 Vault](../emin/catalog.py#L20) | Store private records | Listed. List quoted 0.001 USDC. |
| [✉️ Mail](../emin/catalog.py#L23) | Create mailboxes and handle mail | Listed. |
| [📬 Wallet mail](../emin/services.json#L9) | Read email sent to a wallet at inbox.paymentrequired.com | Listed. Separate from the Pi task Inbox. |
| [📞 Calls](../emin/catalog.py#L19) | Quote and place calls | Listed. |
| [☎️ Phone](../emin/services.json#L13) | Conduct phone interviews | Link only. |
| [🏦 IBAN](../emin/services.json#L2) | Connect a euro account and request transfers | Listed. [Account connection](https://github.com/eminogrande/agent-emin-de/issues/19) pending. |
| [💳 Banking](../emin/services.json#L4) | Manage a bank account or cards | Listed. |
| [💸 Remit](../emin/services.json#L7) | Send money to Tanzania | Listed. |
| [₿ Buy Bitcoin](../emin/services.json#L11) | Create checkout links | Listed. |
| [🔎 Treg](../emin/catalog.py#L77) | Find third-party tools | Pi 014 recognizes links. Opt-in worker search looks for public prices. |
| [🟠 Circle](../emin/catalog.py#L60) | Find paid services | Link recognized. Worker discovery off. |

## Connection review on 13 December 2026

| Path | Last evidence | Next proof |
| --- | --- | --- |
| WhatsApp and local chat | [Pi 014](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md) runs #25 with E5 enabled. This update still needs a Pi run. | Check a mixed request, a correction and a tool link. |
| Daily reflection | [#17](https://github.com/eminogrande/agent-emin-de/pull/17) uses a [local preset](../emin/skills/reflection/SKILL.md). | Rehearse before deployment. Confirm silence alone sends nothing, then greet the assistant. |
| Auto | [Operator report](https://github.com/eminogrande/router/issues/54#issuecomment-7674513680) confirms [402-v0.3.5](https://github.com/eminogrande/router/releases/tag/402-v0.3.5) is deployed. Sponsored chat is intentionally paused. Free chat returned 503 and paid chat quoted 0.001 USDC. | Verify an actual completion before switching the Pi. |
| Account connectors | [Tools PR 11](https://github.com/nuri-com/paymentrequired-tools/pull/11) adds optional read-only settings. The live catalog still exposes only public GitHub review among these providers. | Try one authorized mailbox and repository in isolation. Verify an unrelated wallet needs its own grant. |
| Independent wallet | [Standalone client](https://github.com/nuri-com/paymentrequired-tools/pull/9) uses a separate passkey and pairs the Pi. The registration page responded. The [Pi profile](https://github.com/eminogrande/pi5-server/blob/main/configs/live/config.json) is unpaired per [Pi status](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md). | Verify live contract wallet acceptance before switching. Never copy the old key. The [session key design](ARCHITECTURE.md#wallet-key-derivation-and-co-signing-session-design) adds PRF seeding and MuSig2; not implemented. |
| Tools | [Tools release](https://github.com/nuri-com/paymentrequired-tools/releases/tag/v2026.12.13) reports a real paid review of one public file. HTTP and MCP each exposed 11 operations. The separate IBAN server listed five. | [Check availability before charging](https://github.com/nuri-com/paymentrequired-tools/issues/8). Browser and vault require separate live tests. |

## Pi 014 and the next connection

Solid lines show the reported local setup. Dotted lines show missing connections or disabled paths. Remote counts came from a separate development host.

```mermaid
flowchart TD
    WA["📨 WhatsApp"] -->|Text| Intake["🍓 Pi bridge"]
    WA -->|Audio| Audio["🎙️ Voice"]
    Audio --> Intake
    Intake --> Chat["💬 LFM3 chat"]
    Intake --> E["🧭 E5"]
    E --> Intent["🏷️ Inbox classifier"]
    Intent --> Board["📥 Inbox"]
    Intake -->|Typed control| Notes["🧠 OptMem"]
    Intake -->|Typed control| Timer["⏰ Scheduler"]
    E --> Decision["🧮 Capability classifier"]
    Decision -->|Public facts| Menu["🗒️ Enabled features"]
    Intake -->|Service link| Match["🧰 Local tool directory"]
    Match -.->|No execution| Hub["🧩 Hosted tools"]
    Chat -.->|Disabled| PM["🗂️ Project manager"]
    PM -.-> Workers["🛠️ Workers"]
    Workers -.-> Hub
    PM -.-> Auto["🔀 Auto"]
    Signer["🔏 Wallet pairing code"] -.->|Unpaired| Wallet["👛 Owner wallet"]
    Wallet -.->|Paid inference| Auto
    Wallet -.->|Paid tools| Hub
```

The live profile has an empty tool map and a hub URL. [Pairing](../emin/pair.py) and [x402](../emin/pay.py) ship with the agent. Pairing alone cannot turn on delegation. Circle discovery exists in the worker catalog and is off. A directory entry for treg identifies its site only. The new worker adapter is opt-in and has no purchase function. The owner-only boundary for browser, mail and vault still applies.

## The Pi and the owner

```mermaid
flowchart TD
    Me["👤 You on WhatsApp"] --> WA["📨 Owner's WhatsApp bridge"]
    WA -->|Voice note| Speech["🎙️ LFM3 Audio"]
    Speech -->|Transcript as chat| Jobs["📓 Local journal and queues"]
    WA -->|Chat or caption| Jobs
    WA -->|Typed note or recall| Notes["🧠 Personal OptMem notes"]
    WA -->|Typed reminder| Clock["⏰ Reminder timer"]
    WA -->|Explicit blog draft after update| Draft["📝 Local writing queue"]
    Jobs --> CEA["🧑‍💼 Chief executive agent"]
    Jobs --> E5["🧭 E5 embeddings"]
    E5 --> Intent["🏷️ Inbox classifier"]
    E5 -->|New on branch| Decisions["🧮 Capability classifier"]
    Decisions -->|Description only| CEA
    Intent -->|Proposals| Board["📥 Inbox on the Mac via local tunnel"]
    Board -->|Teach| Intent
    Board -->|Reviewed task| Preset["🪞 Reflection preset"]
    Notes -->|Explicit plan| Preset
    WA -->|First chat after a break| Preset
    Preset -->|Relevant context| CEA
    Clock -->|Owner zone selected| Preset
    Preset -->|Scheduled brief| Out
    Style["✍️ WHATSAPP.md"] --> CEA
    VoiceStyle["🗣️ VOICE.md"] --> CEA
    History["📖 Recent excerpts"] --> CEA
    CEA -->|Conversation| Model["💬 Local LFM3 1.7B"]
    Draft -->|Transcript only| Model
    Model --> Results["📦 Stored results"]
    CEA -->|Pending work notice| Results
    Results -->|Answer| Out["📤 WhatsApp replies"]
    Model -->|Voice only| Topic["🗣️ Optional voice gist"]
    Topic -->|Before answer| Out
    CEA -->|Tool link| Lookup["🧰 Local directory and settings"]
    Lookup -->|Recognition only| Out
    Notes --> Out
    Clock --> Out
    Out --> Me
```

- Text and voice share the conversation. Only typed owner commands can create reminders or durable notes. The transcript of a voice note cannot silently execute a command.
- Local chat uses WHATSAPP.md and up to four recent excerpts of 320 characters each. The default generation limit is 96 tokens. The bridge removes common formatting and long dashes from ordinary prose, preserves links and sends up to three chat bubbles plus the optional voice gist. Say `more` for the next page. Say `Show me the full text` for the stored answer. Neither extends a model cutoff.
- The Inbox records suggestions independently. A preference can get a natural reply without an automatic memory write. The Inbox label cannot suppress an answer. The separate capability classifier can select a direct response, so test mixed questions too. No task starts just because E5 classified it.
- `/new` starts a fresh conversation. The journal, saved notes, reminders and Inbox persist. Earlier replies and drafts stop appearing through the chat shortcuts. `/feedback` records a private correction. Teach changes the local classifier. Neither retrains LFM3.
- Explicit drafts use the existing local queue and the same model slot. Chat can still wait for the model during generation. The local journal holds both source and result. No blog text goes to Auto, GitHub or OptMem automatically.

## When delegation is enabled

```mermaid
flowchart TD
    Owner["👤 You"] --> Chief["🧑‍💼 CEA keeps the conversation"]
    Chief -->|Short lookup| Read["📖 Configured read-only tool"]
    Chief -->|Brief and limits| Queue["📅 Durable project jobs"]
    Chief -->|Pause, steer or stop| Queue
    Queue --> PM["🗂️ Project manager"]
    PM --> Workers["🛠️ Workers"]
    Workers -->|Evidence| PM
    PM -->|Outcome and blocker| Journal["📓 Stored report"]
    Journal -->|Short page| Owner
    Chief -.->|Hosted chat| Auto["🔀 Auto chooses remote inference"]
    PM --> Auto
    Workers --> Auto
    Workers --> Tools["🧰 Find and use enabled tools"]
    Tools --> Hub["🧩 Hosted tools"]
    Tools --> Extra["🧷 External directory"]
    Tools --> MCP["🔌 Configured MCP server"]
    Wallet["👛 One paired owner wallet"] -->|Paid inference| Auto
    Wallet -->|Paid operations| Tools
    Owner --> Private["🗝️ Owner permissions"]
    Private --> Vault["🔐 Vault"]
    Private --> Browser["🌐 Browser"]
    Private --> Mail["✉️ Mail"]
    Hub -->|One allowlisted public file| Orb["🛰️ Isolated review worker"]
    Orb -->|Poll the result| Workers
    Hub -.->|Future| GitHub["🐙 GitHub"]
```

The Pi assistant profile keeps local chat tool-free. A hosted model can request a tool, but the harness executes the call. A selected skill explains how to use it. The wallet signs outside the model. The [tools hub](https://github.com/nuri-com/paymentrequired-tools/blob/main/README.md) verifies the paying address. Local OptMem and hosted memory are separate stores. Payer-scoped notes do not migrate by matching names.

[Auto](https://github.com/eminogrande/router/tree/paymentrequired) and the tools service have separate payment gates. A sponsored failure does not authorize spending. The paid public file review used the hub's own Orb dispatcher. It does not prove the router's Orb path or Pi delegation works.

## First useful test

1. Type `Draft a blog post: I tested a tiny assistant. I wanted one thought per message. The first version spoke for too long. I am still testing it.` Or type `Blogentwurf: …` in German. Use a short transcript in the same message.
2. Wait for the private draft notice. Type `Show me the full draft` or `Zeig mir den ganzen Entwurf`. Check facts, tone and omissions. A failed generation must never look like a completed post.
3. In a separate local checkout of [emin.de](https://github.com/eminogrande/emin-de), run `npm run new -- --lang en --category agents-ai --format note --author emin "Your title"`. Use the site's own metadata and voice checks. Keep the transcript private, `draft: true` and `reviewed_by_human: false`. Mark AI assistance. Run `python3 plugins/check_draft.py PATH_TO_DRAFT PATH_TO_LOCAL_TRANSCRIPT` and `npm run check`. This step is manual today. A public draft PR exposes its content even if the site skips it.
4. Future GitHub test: scope access to one repository, propose one new post, run its tests, review the diff, then decide whether to publish. Repeat on a private test repository before enabling coding work.

## What to measure

Compare fresh English and German prompts and a conversation with corrections. Check time to first useful reply, unwanted actions, grounded facts, unfinished generations, bubbles, output tokens and owner feedback. For short style, collect pairs of the actual answer and the owner's preferred rewrite. Keep raw chats private. Evaluate on new prompts. Only retire E5 after a combined model also matches intent quality, interruption handling and latency on the same Pi.
