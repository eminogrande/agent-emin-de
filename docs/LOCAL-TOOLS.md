# Run a single tool locally

[Source map](ASSISTANT-MAP.md) · [Editable examples](../scripts/decision-seed.json) · [What is still fixed](DECISIONS.md) · [Pi 014](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md)

[Choose a location for each module](ASSISTANT-MAP.md#where-each-module-runs) · [Model specifications](DECISIONS.md#exact-models)

**Start with the test profile.** Local data stays on this machine. The assistant can describe its active controls without opening a note or task. A second agent can use one local capability without running the chat model. The hosted catalog is separate.

```mermaid
flowchart TD
    In["📨 WhatsApp"] -->|Text| Owner["🍓 Owner bridge"]
    In -->|Audio| V["🎙️ Local speech"]
    V -->|Transcript| Owner
    Owner -->|Chat job| E["🧭 Shared E5"]
    E --> D["🧮 Capability classifier"]
    D -->|Confident| Menu["🗒️ Enabled features"]
    D -->|Unsure| Chat["💬 LFM3 chat"]
    E --> Intent["🏷️ Inbox classifier"]
    Intent --> I["📥 Inbox"]
    Owner -->|Typed save or explicit lookup| N["🧠 Local notes"]
    CLI["💻 CLI"] --> Switch{"🔌 Selected module"}
    Client["🧰 MCP client"] --> Switch
    Switch -->|Explicit selection| Status["🗺️ Setup"]
    Switch --> Directory["🔎 Service directory"]
    Owner --> Directory
    Switch --> N
    Switch --> I
    Switch --> T["⏰ Reminder queue"]
    Switch --> V
    Switch -->|Optional process| D
```

## Owner chat with online tools enabled

The owner trial requires `owner_tools` and hosted discovery. After activation, asking for a wallet balance opens a passkey approval when needed. Sending a public MCP URL discovers compatible reads. The owner’s short answer to a public lookup question goes to the displayed host. The [trial guide](../README.md#owner-requests-on-the-pi) covers supported inputs and examples.

## Pick what runs

Merge the relevant keys into an existing owner configuration in `~/.emin/config.json`. Leave unrelated settings intact. Missing feature switches preserve the existing controls. Existing booleans still work. False blocks the feature, true keeps its configured paths. You can also use `off`, `local`, `hosted` or `both` for memory, reminders and discovery. The settings filter available paths. They never add a server or pair a wallet. Restart affected processes after a change.

The example keeps owner notes and reminders local and allows both discovery paths when configured.

```json
{
  "features": {
    "memory": "local", "inbox": true, "reminders": "local", "voice": true,
    "decisions": true, "drafts": true, "reflection": false, "discovery": "both"
  },
  "treg": false
}
```

- **Memory** covers manual personal notes and automatic agent memory. The separate top-level `memory` selects automatic memory mode. Setting that to `"off"` alone still allows explicit local notes. The hosted path needs `memory` set to `hosted` at the top level and a configured hub. With both allowed, manual local notes stay separate from that store. If the selected path is disabled there is no automatic fallback. Set `features.memory` to false to block both. No records are erased.
- **Inbox** pauses collection while the service runs. **Decisions** can stay on with Inbox off. Both use the same local E5 process on the Pi. Set both off and omit the service if you only need CLI tools.
- **Reminders** pauses scheduling and delivery. Existing reminders can become due when re-enabled. Typed cancellation still works. In the assistant profile, stats mode includes the one-off cancellation command. The hosted switch covers the entire hub scheduler including all `tasks.*` operations. Switching it off never cancels an existing remote job. **Reflection** has its own [consent and time zone](DAILY.md).
- **Voice** also requires the top-level `voice` flag, ffmpeg and a local model. **Drafts** use local generation. The adapter still needs this checkout and an initialized owner home. Independent packages are tracked in [#22](https://github.com/eminogrande/agent-emin-de/issues/22).
- **Discovery** controls local link recognition and public directory lookup separately from online catalog searches. Explicit owner calls by exact operation retain their own access checks. Worker Treg queries require explicit opt-in. Wallet pairing, roles, remote endpoints and delegation keep their own settings.

## Use a trusted local client

Run from the checkout. The owner chooses the home and optional group when launching the process. Stdio grants that client all listed reads and writes in its group. Use a disposable owner home for new clients. Never expose this adapter as an unauthenticated network service.

```sh
python3 -m emin.offline --home "$HOME/.emin" list
python3 -m emin.offline --home "$HOME/.emin" --only discovery call discovery.lookup '{"service":"IBAN"}'
python3 -m emin.offline --home "$HOME/.emin" --only inbox call inbox.list '{}'
python3 -m emin.offline --home "$HOME/.emin" --only memory mcp
```

The last line is the launch command for an MCP client. Set the checkout as its working directory. To keep argument text out of process listings, pipe JSON into a CLI call with `-` as its last argument.

| Group | Operations | Local dependencies |
| --- | --- | --- |
| 🗺️ status | `status.read` with an empty object | [Setup snapshot](SETUP.md) requires `--only status`. It stays out of the default list. |
| 🧠 memory | `memory.note` with text, `memory.recall` with a literal term | [OptMem](../src/memo) personal store |
| 📥 inbox | `inbox.list` with optional status reviewed, proposed or all | Existing [Inbox tables](../scripts/assistant.py). Reviewed tasks by default |
| ⏰ reminders | `reminders.list`, `reminders.create` with text, every and optional count, `reminders.cancel` with id | Existing WhatsApp tables. Creating or cancelling needs a linked owner. Delivery needs the running bridge and internet |
| 🎙️ voice | `voice.transcribe` with base64 audio | [Local speech](../emin/voice.py), maximum 4 MiB and one minute |
| 🔎 discovery | `discovery.lookup` with a service name or URL | Public [directory](../emin/services.json) only. No network access, installation or private settings |
| 🧮 decisions | `decisions.classify` with short text returns topic and language | E5 Python environment and checked local weights. Set `EMIN_E5_DIR` for nonstandard locations |

No LFM chat server, remote key or wallet is needed for these operations. CLI and MCP share [one implementation](../emin/offline.py). Listing checks configuration and prerequisites. A running model must still answer for transcription to succeed. The separate decisions process loads E5 on first use. Keep it open for repeated calls.

## The online path

```mermaid
flowchart TD
    Agent["🗂️ Online worker"] --> Find["🔎 Discover"]
    Find -->|Public metadata| Treg["🧭 Treg listings"]
    Find -->|Supported operations| Hub["🧩 Tools hub"]
    Agent --> Auto["🔀 Auto inference"]
    Hub -->|Quote| W["👛 Paired wallet"]
    Auto -->|Paid quote| W
    W -->|Verified payment| Op["🔑 Payer scoped operation"]
    Op -->|When enabled| GitHub["🐙 GitHub authorization"]
    Op -->|When enabled| Gmail["📧 Gmail authorization"]
```

[Auto 402-v0.3.5 is deployed with sponsored chat paused](https://github.com/eminogrande/router/issues/54#issuecomment-7674513680). [Tools PR 11](https://github.com/nuri-com/paymentrequired-tools/pull/11) adds read-only Gmail and GitHub profiles for separate testing. Provider approval still belongs to the owner. Neither change pairs the Pi.

The regular online agent can use `cea_model` set to `auto` without local LFM. Keep the local WhatsApp trial isolated. Enabling the offline adapter does not activate remote execution, copy a note or pair a wallet.

- [Treg](https://treg.to) supports [public discovery and unsigned price checks](#treg-discovery) when enabled.
- [Hub](https://tools.paymentrequired.com/tools.json) lists supported operations. The client checks its own known names against the live list for GitHub and Gmail. A verified x402 payer can identify an account within the hub. Private provider data still needs a separate account grant. Currently only GitHub public-file review is listed for those connectors.
- Hosted memory and scheduled tasks already have payment challenges. Shared storage across devices, hosted Inbox, transcription and the decision model remain open. No local record or voice clip is synced automatically.

## Treg discovery

With `treg` set to true and hosted discovery enabled, workers can use `find` with one to four public keywords after `treg`. Those keywords go to Treg. Each lookup returns up to three listings. No credentials or payment signatures are sent.

| Worker query | What it checks |
| --- | --- |
| `treg free` | Tools with a zero usage fee that require a Treg account. Topic searches show limited trials separately. |
| `treg web search` or `treg weather` | Estimated cost (`usd_estimate`), `wallet_payable`, `x402_listed` and the minimum upfront payment (`wallet_minimum_usd`) when listed. |
| `treg quote web search` | The current Base USDC x402 challenge for a fixed Perplexity Fast sample. The agent stops at HTTP 402. |

Only the exact quote query sends a sample. It verifies an active x402 listing, then submits the public words “IANA reserved example domains” to `treg.to/call/perplexity.web.search.fast`. The sample contains no conversation text. The response reports `estimated_cost_micro` and `micro_usdc`, the requested upfront payment, in millionths. A paid call can leave the difference as Treg credit. This check never opens a wallet or retries with payment.

## Pi handover

1. Start from the reported Pi 014 baseline, `6b850b8`. Verify the new merged commit against the reviewed change. Verify the deployment checkout and keep the current home and service overrides.
2. Run `bash scripts/pi-assistant.sh check`. This includes the capability calibration and focused tool tests. Check `python3 -m emin.offline --home "$HOME/.emin" --only status call status.read '{}'` against the expected device settings. Run the [replays](ASSISTANT-TESTS.md) against the Pi's actual loopback chat port. They use disposable homes. Record misses as well as scores.
3. With jobs and outgoing sends idle, run `bash scripts/pi-assistant.sh enable` from the same checkout as the two owner services. This refreshes their environment, including `EMIN_DECISION_PORT=18788`. Pi 014 already has the setting. Verify `curl -fsS http://127.0.0.1:18788/ready`.
4. Ask what model is configured, send `iban.paymentrequired.com`, say “try it” by voice and switch to an unrelated question. [Expected behavior](SETUP.md). Confirm a brief voice summary, accurate status, no private read and zero charges. Up to four bubbles including the summary. Retest after switching one component off in a disposable profile.
5. Record the SHA, results, settings changed and rollback in the next Pi report. To revert, restore the previous checkout and service overrides, reload the user units and restart them together when idle. Keep the current database.
