# How does the assistant know what it can do?

[Module map](ASSISTANT-MAP.md) · [Edit the questions](../scripts/setup-cases.json) · [Test results](WORKBOOK.md#setup-and-follow-ups) · [Pi handover](LOCAL-TOOLS.md#pi-handover)

**Try asking by voice after sharing a service link.** In the local assistant profile, “can you test it?” should give a short check of what you meant and an honest answer about access.

> you mean whether i can test IBAN?
>
> i can’t test IBAN here, it isn’t connected

Asking “what is an IBAN?” remains an ordinary chat question. Asking “what does the IBAN tool do?” reads the service description. The current Pi chat cannot install it, sign in to it or execute a paid request. IBAN linking still requires a Nuri passkey. The [independent account work](https://github.com/eminogrande/agent-emin-de/issues/19) is separate.

## One message on the Pi

This shows local assistant mode. The [complete map](ASSISTANT-MAP.md#where-each-module-runs) shows which components also have hosted versions.

```mermaid
flowchart TD
    W["📨 WhatsApp"] -->|Voice| A["🎙️ Transcription"]
    W -->|Text| T{"🍓 Owner control?"}
    T -->|Yes| C["🧰 Requested operation"]
    T -->|No| J["📓 Chat job"]
    A --> J
    J -->|If enabled| E["🧭 E5"]
    E --> B["🏷️ Inbox classifier"]
    B --> I["📥 Suggestions"]
    E --> Q["🧮 Capability scores"]
    E --> S["🗺️ Setup scores"]
    S --> R{"🔀 What is being asked?"}
    Q --> R
    J -->|E5 unavailable| R
    R -->|Service| D["🔎 Directory"]
    R -->|Setup| F["🔌 Current settings"]
    R -->|Ordinary chat| L["💬 LFM3"]
    D --> O["📤 Short reply"]
    F --> O
    L --> O
    C --> O
```

- **Two independent decisions.** The Inbox can propose work. The reply path can explain what is available. Neither prediction authorizes an action. E5 represents text numerically. The Inbox and reply classifiers use those representations for separate tasks.
- **One pass for a capability question.** Two small sets of learned weights score the same vector. The first covers existing tool questions. The second covers setup, wallet, audio and service questions. A confident specific label takes priority. Asking what a service does returns its purpose. Asking to test it checks its local status. A two-part question can need separate scores for the parts. The [thresholds and arbitration](../scripts/decisions.py) are fixed. Changing a label cannot grant a permission.
- **Short context.** A service follow-up checks the immediately preceding chat result, inside the current session. A new link replaces the old match, including when the new link is unknown. If both recent exchanges are capability readouts, only the latest is included in the next ordinary model request. The journal keeps both. A mixed reply with generated content stays in context.
- **When uncertain.** The bridge still recognizes simple links without E5. More varied phrasing can fall through to local generation. A language model can be wrong. The [local chat path](../emin/agents.py) gives it no executable tools.

## Which facts go where?

| Question | Evidence | Limit |
| --- | --- | --- |
| Which model runs here? | [Configured chat model](../emin/profile.py) and local assistant mode | Recognized LFM IDs give family and size. Arbitrary paths and aliases are hidden. The Pi preflight checks the configured ID against the server. |
| Can you hear voice messages? | [Switch, ffmpeg and local speech configuration](../emin/offline.py) | A local endpoint alone cannot prove the model identity or current health. [Pi 014](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md) reports LFM3 Audio 2B. |
| Can you pay? | Presence of the local pairing file | Contents never enter the reply. A file gives no proof of a balance, a valid key or permission to spend. Local chat has no payment action. |
| Is this link usable? | [Directory](../emin/services.json) and configured services | No navigation or installation. Only [verified MCP roots](../emin/links.py) accept the extra MCP path in the directory. |
| Where are my notes? | [Enabled text controls](../emin/features.py) | OptMem keeps personal records. Automatic recall remains off. Setup questions never load the notes themselves. |

## Edit a single part

- [Chat style](../emin/WHATSAPP.md) and [voice frame](../emin/VOICE.md) control presentation. The owner may override them locally. SOUL and OptMem hold no copy of this diagram or the device state.
- [Tool examples](../scripts/decision-seed.json) and [setup examples](../scripts/status-seed.json) train local classifiers on startup. [Short answers](../emin/capabilities.json) and [service matching](../emin/links.py) turn their labels into messages. This is separate from fine-tuning the chat model.
- [Trusted local clients](LOCAL-TOOLS.md#pick-what-runs) can request only the setup interface with `--only status`. Other clients keep their previous access. Setting `features.status` to false disables the interface and hides setup replies.

```sh
python3 -m emin.offline --home "$HOME/.emin" --only status call status.read '{}'
python3 -m emin.offline --home "$HOME/.emin" --only status mcp
```

The first command prints a small configuration snapshot. The second starts the same module over standard input and output for a trusted MCP client. Neither command starts an internet service.
