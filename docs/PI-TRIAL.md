# Pi assistant trial

Created: 2026-12-21
Last edited: 2026-12-21

The WhatsApp and Raspberry Pi assistant trial. This text moved from the top of `README.md`, which now describes the server agent only. Two words changed: the goal "Routing" is "Dispatch", and "Automatic routing of proposed tasks" reads "Automatic dispatch". Line references and the "Current Pi trial" sentence are as written on 2026-12-13; [issue 36](https://github.com/eminogrande/agent-emin-de/issues/36) tracks the sentences that still tell agents to keep payments off. The runtime design is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Owner requests on the Pi

Ask in ordinary language or send a tool link. The owner chat checks for tools before asking the local model to answer. Ask directly for your balance or send the wallet link by itself. A quoted request, lost-wallet story or question about how wallets work does not start pairing. Never send account details in a message.

| Owner message | What happens with the test profile enabled |
| --- | --- |
| “Can you use the wallet tool and we check my balance?” or `wallet.paymentrequired.com` | Read the balance if linked. Otherwise offer one passkey approval link. |
| “Connect it” after a wallet question | Reuse a pending request. |
| “Done” after approving on `passkey.paymentrequired.com` | Fetch the grant, keep the key private and return the Base USDC balance. |
| “Show my wallet addresses” or “Show my wallet history” | Show test identities or count local operations. Leave these addresses unfunded. |
| “Test Auto Router” or “Search treg.to for weather” | Check the current quote or public directory without paying. |
| `https://learn.microsoft.com/api/mcp` followed by “Azure Functions” | Discover a public search tool, ask for a topic and return a short extract. The public topic goes to Microsoft. |

Send a public HTTPS endpoint ending in `/mcp` or identify the link as an MCP in the message. The assistant remembers compatible tool names and addresses. Try “use Microsoft docs search for storage” later. It can run simple, explicitly read-only tools that take no inputs or one short public text input. It can list other tools but cannot operate arbitrary authenticated, paid, multi-input or write tools. Use trusted links only. A server’s read-only declaration is self-reported.

For the owner trial, `owner_tools: true` enables these typed network requests. Treg also requires `treg: true`. The isolated HTTP probe stays offline. Voice and captions cannot start a grant. The Pi sends wallet requests to `https://wallet.paymentrequired.com/mcp`. It checks the service identity and read-only actions before sharing a private request ID or key. For this trial the installer also supplies a private, numeric wallet IP. The agent connects directly to that address while verifying the TLS certificate for the wallet host. A missing or unavailable address stops pairing. No DNS or proxy fallback can select the existing service. The wallet starts a grant with `https://passkey.paymentrequired.com/mcp` and returns a browser approval link on that origin. The release can be installed with the owner switches off. Enable the trial only after both services pass the readiness check. The CLI wallet stays separate. See [architecture](ARCHITECTURE.md) and [offline regression tests](../tests/test_owner_tools.py).

## Assistant at a glance

[How the agent knows its setup](SETUP.md) · [Offline modules and switches](LOCAL-TOOLS.md) · [What decides the answer?](DECISIONS.md) · [All components and source files](ASSISTANT-MAP.md#which-part-does-what) · [Edit scenarios](../scripts/assistant-cases.json) · [Read the replies](ASSISTANT-RESULTS.md) · [Run a test](ASSISTANT-TESTS.md) · [One MCP server per capability](https://github.com/eminogrande/agent-emin-de/issues/22)

**Choose where each capability runs.** Notes, scheduling and discovery have [independent location settings](LOCAL-TOOLS.md#pick-what-runs). Other rows show the target design. A conversation can run on the device with no wallet, remote tools or network. WhatsApp itself needs connectivity. Use local input when disconnected.

[![Local and hosted options for each module, with availability](modules.svg)](ASSISTANT-MAP.md#where-each-module-runs)

A device can keep voice and memory local while using paid Auto for chat. With both paths enabled, choose one destination per operation. Enabling both never implies automatic copying or a second execution. [Exact model names and the two classifiers](DECISIONS.md#exact-models) · [What is implemented today](ASSISTANT-MAP.md#where-each-module-runs)

[Pi 014](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md) runs #25. This update adds [tool conversations](../scripts/tool-conversation.json) and a local directory that another agent can query by name or link. The directory can explain a service or check its local connection state. Asking to test a service cannot sign in or spend money. When a short tool question names two alternatives, reply to the clarification with one exact name. The assistant checks that directory entry without connecting. [Run the new conversation](../scripts/setup-cases.json) · [Results and limits](WORKBOOK.md#setup-and-follow-ups)

[Ten operations](../emin/offline.py) run on demand in seven groups. The setup snapshot requires an explicit `--only status`. [E5](../scripts/intent.py) embeds text for the Inbox and [local decisions](../scripts/decisions.py) trained with editable [tool](../scripts/decision-seed.json) and [setup](../scripts/status-seed.json) questions. Capability answers use [enabled features](../emin/features.py) without reading personal records. [New rehearsal results](WORKBOOK.md#local-capabilities) include the remaining recall failures.

**Check one saved note.** Type `Remember this: My seat preference is window, row 18.` and then `Start a new chat`. Ask by text or local voice, “What did I save about my seat preference?” The bridge returns the saved line. For an audio query, try “What do my notes say about my seat preference?” Try “Show me my open tasks” or “What reminders do I have?” for the two lists. The [bridge tests](../tests/test_owner_reads.py) run with `python3 -m unittest tests.test_owner_reads`. These are direct requests. A vague topic prompts for a keyword. Starting a fresh chat discards queued private lists, including retries, but keeps saved notes, tasks and scheduled reminders. Broader questions such as “Which seat do I prefer?” can still miss. The [similarity experiment](ASSISTANT-TESTS.md) runs in temporary test accounts only.

[Pi 014, wallet and remote services](ASSISTANT-MAP.md#pi-014-and-the-next-connection) · The deployed local profile has no paired wallet or callable model tools.

**Try a voice note.** Ask one question, then try a request with two jobs and a restriction. Check the brief paraphrase and the answer separately. Ordinary text gets up to three bubbles. Voice can add a short preview. Ordinary voice chat stays in the journal and reaches the Inbox for review. Direct lookups bypass generation and task proposals. No automatic dispatch.

**Try a link.** Ask “Can you use iban.paymentrequired.com, please?” then ask if it can be connected. The assistant checks a small local directory and configured endpoints. A match does not establish account access. See [what you can edit and what code enforces](PI-ASSISTANT.md#where-behavior-lives).

**Check a search price.** Enable [Treg discovery](LOCAL-TOOLS.md) and ask a worker to use `find` with `treg web search`. For a live price check use `treg quote web search`. The worker sends a fixed public sample to Perplexity Fast through Treg and stops at the payment request. An estimated $0.001 search can require 0.01 USDC upfront. No funds move. Use `treg free` for listings that require a Treg account but have no usage fee.

[Daily check-ins](DAILY.md) use an editable [reflection preset](../emin/skills/reflection/SKILL.md). After a long break the assistant waits for you to write. Scheduled messages start only after you choose a time zone. Type `pause check-ins` to stop them.

[How the assistant works](ASSISTANT-MAP.md) · See what runs on the Pi, what needs a wallet and how the Inbox relates to chat.

In the local assistant trial, type `Draft a blog post: <short transcript>` or `Blogentwurf: <Text>`. Ask `Show me the full draft` for the private draft. No publishing or GitHub credentials. For ordinary answers, say `more` for a page or `Show me the full text` for the stored reply. The Inbox sorts a copy in the background. Its labels cannot replace a chat reply. Type `Remember this: I prefer tea`, `Recall: tea`, `Start a new chat` or `Show my inbox`. Existing shortcuts still work. Photos get an honest limitation and captions stay local for follow-up. No image recognition is installed.

[Phone checks and sanitized coaching examples](PI-ASSISTANT.md#phone-rehearsal) cover ordinary questions, a long transcript, captions and tool boundaries. [GitHub review in an Orb](https://github.com/nuri-com/paymentrequired-tools/pull/6) is an optional hosted operation for one enabled source file. The Pi trial stays local.

## Test a message over SSH

A device running the local profile can answer a text message without a phone. Run the [loopback probe](ARCHITECTURE.md#loopback-chat) in the Inbox Python environment with its existing E5 weights. It keeps one separate test conversation across restarts. Use synthetic notes and tasks. Your WhatsApp history and real Inbox stay separate.

```sh
umask 077
mkdir -p ~/.config/emin-probe
test -e ~/.config/emin-probe/token || python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > ~/.config/emin-probe/token
~/.local/share/emin-e5/bin/python -m scripts.probe --token-file ~/.config/emin-probe/token
```

From another shell on the same device, check `curl -fsS http://127.0.0.1:18790/ready`. Send one message with the local token. An SSH client can run this same command on the device.

```sh
printf 'Authorization: Bearer %s\n' "$(cat ~/.config/emin-probe/token)" |
  curl -fsS -H @- -H 'Content-Type: application/json' -d '{"text":"What is the capital of Italy?"}' http://127.0.0.1:18790/chat
```

Expect JSON with a `replies` array. A ready server identifies the revision loaded at startup. A chat also exercises inference when the message requires it.

## What a good assistant does

Keep one conversation open while work continues. The owner should be able to change direction at any moment. These are the product goals and the checks for each iteration.

| Goal | How to judge it |
|---|---|
| Natural conversation | Answer the question first, in the owner's language. Usually one short thought. At most four WhatsApp bubbles at once. Keep receipts, internal numbers and debugging out of ordinary chat. Check both voice and text. |
| Inbox and steering | Keep the complete request. Separate questions, ideas, changes, constraints and tasks. Group tasks by project, importance and urgency. Correct or archive suggestions. A question, quotation or cancellation must never start unwanted work. |
| Dispatch | Talk locally when possible. For longer work the executive should delegate a bounded brief, remain available and relay verified results. Auto chooses the remote model. A project manager coordinates workers. Check a mid-task interruption and an outage. |
| Tool use | Offer only relevant tools with short, clear inputs. Verify outcomes against receipts. Count wrong actions, repeated calls, bad arguments, failures, dead ends, tokens and cost. Never treat an offer to act as completion. |
| Continuity and learning | Keep a small recent context. Save durable facts separately. Keep tasks and notes across a new conversation. Teach intent from explicit corrections. Evaluate on fresh bilingual examples before changing a model. |

**Check a handoff** · Run `python3 -m scripts.report_check --port 9933` against a local model. Compare each answer with the expected outcome, especially uncertain payments, unsent mail and late corrections. [Assistant tests and tradeoffs](PI-ASSISTANT.md#worker-reports). Workers discover enabled hub operations on demand. Keep mailbox keys, vault data and browser capabilities in owner tools.

**Current Pi trial** · Local conversation, explicit notes, reminders and a review-only Inbox. Automatic dispatch of proposed tasks, paid tools and autonomous work stay off. [Roadmap and training](https://github.com/eminogrande/agent-emin-de/issues/4) · [Inbox](https://github.com/eminogrande/agent-emin-de/issues/8) · [Pi status](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md) · [Change history](https://github.com/eminogrande/pi5-server/blob/main/CHANGELOG.md)

## Test the conversation

Run `python3 -m scripts.whatsapp_check --port 9933` with one local model. Compare six synthetic English and German messages in a temporary outbox. The test makes no WhatsApp sends. Follow the [handover checklist](PI-ASSISTANT.md#handover-after-each-pi-change) before calling a build ready.

[Pi assistant and WhatsApp trial](PI-ASSISTANT.md) · With the existing local LFM3 profile, run `bash scripts/pi-assistant.sh check` to rehearse or `bash scripts/pi-assistant.sh enable` to activate the owner Inbox. Voice notes enter local chat. Use `/stats on`, `/feedback ...`, `/remember ...`, `/recall ...` and `/inbox`. The optional E5 classifier learns from owner corrections. All suggestions stay in review. No new inference provider, automatic spending or autonomous tool access.

Run `python3 -m emin.metrics` on the Pi to see how often local replies finished normally or hit the output limit. The summary counts known finish reasons without message text.

Try the [Inbox preview](INBOX.md) for mixed English and German requests. Run `python3 scripts/inbox.py` for 32 offline examples. The private practice page now links to an editable priority view. Suggestions never start work.

Vault records and browser sessions belong in an owner-controlled terminal, not a model reply. Agent tools block those services before payment. Never paste passwords, session links or pairing responses into chat.

Try [11 everyday requests](EMIN.md#daily-workflow-trials) with `python3 scripts/daily.py --port 9931`. Repeat with `--no-memory` to compare unwanted calls and input tokens. Exact tool names now return a single short usage hint. Use `python3 scripts/check-services.py` to test the public routes without signing anything.

Run `python3 scripts/scenarios.py` against the Pi’s loopback model for 15 checks with disposable notes, jobs and a verified worker file. Add `--web` for the [private practice page](EMIN.md#private-pi-trials). Use `/new` for a fresh chat while preserving notes and tasks. Local production chat still has no tools.

Compare a running local model with `python3 scripts/local-check.py --verbose`. No actions execute. Optional [Liquid audio](EMIN.md#optional-liquid-audio-on-the-pi) uses a separate loopback server. Hosted profiles keep voice in review. The local profile answers voice as chat. Downloads preserve WhatsApp’s signed query and verify the exact media URL path and both checksums.

Optional hosted profile · Free Auto needs an active sponsor. [The router operator](https://github.com/eminogrande/router/issues/54#issuecomment-7674513680) confirmed that sponsorship is paused on 402-v0.3.5. The free route returned 503. If its queue fills, the agent shows the wait time instead of retrying or switching to a paid call. Optional 32-token offline drafts and on-device Whisper Tiny keep the inbox responsive. New pairings require the [PaymentRequired Safe service](https://github.com/nuri-com/paymentrequired-tools/blob/feature/independent-safe/ops/wallet.md). Keep the Pi unpaired until deployment and review. See [the upgrade guide](EMIN.md#pi-release--starter-offline-mode-and-voice).

Registration and Safe co-signing default to `https://wallet.paymentrequired.com`. To test the alternate host after deployment, set `EMIN_WALLET_ORIGIN=https://passkey.paymentrequired.com` for both the pairing command and the agent process. Only those two exact origins are accepted. Omit the trailing slash. Unset the variable to restore the default. This changes the registration and co-signing URLs only. Safe v2 proof labels, keys and balances stay unchanged. Verify the same Safe and co-signer before use.

Offline Python and legacy checks run in [GitHub Actions](../.github/workflows/agent-checks.yml). The separate hosted profile can start with sponsored Auto chat. Use `/wallet atlas` for a registration link. Pair a funded wallet on the Pi to unlock paid Auto. The CEA has its own queue. Use /steer and /status during work. Optional memory and tool discovery are configured in [the Pi guide](EMIN.md). Passkey pairing needs a deployed PaymentRequired wallet page. A checkout does not deploy a server.

## Agent Emin for Raspberry Pi 5 · Python preview

Run `python3 -m emin doctor` from the checkout if chat is stuck. It checks the service lock, queue, signing dependency and local model list. A stopped service leaves requests queued. See [startup troubleshooting](EMIN.md#startup-troubleshooting).

The Pi 013 assistant uses local chat. In the separate hosted profile Auto handles normal messages. Send `/local question` to run a single text request on a slow loopback model without blocking the CEA. The Mac can run a separate foreground test. See the [release checklist](EMIN.md#release-checklist) and run `python3 scripts/check-services.py` to check the hosted routes without a wallet.

Opt in to local conversation with `"cea_model": "local"` in the JSON config. Ordinary WhatsApp and terminal chat then use `local.url` and `local.model`, WHATSAPP.md on the phone, SOUL in the terminal and recent chat, with no Auto or starter fallback, no tools or payments, and work paused. Local terminal conversation allows 512 reply tokens. Local WhatsApp uses WHATSAPP.md and a 96-token ceiling. A partial answer ends with an ellipsis. Send `/more` to read additional stored bubbles when offered. Restart the runner after editing. Local voice transcripts support direct questions about saved notes, tasks and reminders. They bypass slash commands and cannot save notes. Revert by restoring the previous config and restarting.

[Setup, commands, WhatsApp and payments](EMIN.md) · [Runtime design](ARCHITECTURE.md)

Start with `python3 -m emin init`, then run `python3 -m emin serve` and `python3 -m emin chat` in separate terminals. The Python path has no Node, Hermes or pi-durable dependency. It uses selected Mote functions, hosted inference, SQLite and OptMem. One optional CEA signing wallet funds every role without per-call prompts. The WhatsApp personal agent bridge is opt-in. Free chat requires the sponsor endpoint to be enabled.

A job paused while signing releases its reservation if the payment request never reaches the transport. Auto rechecks for unresolved payments before signing. Malformed quotes, receipts or completion envelopes fall back to free inference; an unconfirmed signed charge stays held. Check `python3 -m emin charges` before reconciling it. Tool calls are not retried.

WhatsApp pins the first sender with a valid message ID and nonblank text, so the owner must message first. For [local WhatsApp follow-ups](EMIN.md#whatsapp-personal-agent), send `/remind 1h 3 Call Sam` to receive three hourly reminders. Stop with `/remind cancel ID`. The bridge needs no hub, model or payment for these reminders.

For new work the chat agent dispatches a short brief. The project manager must assign it before reporting a result; a missing assignment pauses the job. See the [PaymentRequired skill](../emin/skills/paymentrequired/SKILL.md) for discovery and payment recovery.

With a hub configured, `reminder` finds `tasks.create`. Poll `tasks.events` for results; hosted reminders do not push to WhatsApp.

The old daemon remains available independently during the transition. No existing deployment or data is migrated by checkout.
