# What decides the answer?

[Every component and its source](ASSISTANT-MAP.md#which-part-does-what) · [Editable test pairs](../scripts/capability-pairs.json) · [Measured replies](ASSISTANT-RESULTS.md) · [Pi deployment record](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md)

**The Pi has two parallel paths.** A local model can answer while a separate process labels the message for review. The Inbox does not choose which tools the model can use. That explains how a message can appear in the Inbox while the assistant says it cannot see tasks.

[Local tool groups and switches](LOCAL-TOOLS.md) · [New measurements](WORKBOOK.md#local-capabilities)

## Exact models

[Where each module runs](ASSISTANT-MAP.md#where-each-module-runs) · [Installed models and hashes](https://github.com/eminogrande/pi5-server/blob/main/configs/models.md)

| Role | Model or algorithm | Output |
| --- | --- | --- |
| 💬 Local conversation | AtomicChat **LFM3-1.7B Uncensored AD**, Q4_K_M, reasoning disabled | Replies and short voice summaries |
| 🎙️ Local transcription | LiquidAI **LFM3 Audio 2B**, Q4_K_M with matching projector | Transcript of a voice note |
| 🧭 Shared local encoder | [Xenova/multilingual-e5-small](../scripts/intent.py#L10-L34), quantized ONNX, pinned revision `761b726d` | A 384-number vector for a text fragment |
| 🏷️ Inbox classifier | [Weighted multiclass ridge regression](../scripts/intent.py#L73-L97), regularization 0.1 | Task, idea, question, preference, hold, change or detail. Owner corrections get weight 6. Known text can use its saved label. |
| 🧮 Capability classifier | [Multi-output ridge regression](../scripts/decisions.py), regularization 0.1. Added in PR #25 | Chat, tools, installation, name, memory, vision or web, plus a language estimate. |
| 🗺️ Setup classifier | [Separate ridge weights](../scripts/status-seed.json) on the same E5 vector | Setup, wallet, audio, retry, purpose or chat, plus a language estimate. |
| 🛰️ Hosted difficulty encoder | [EmbeddingGemma 2](https://github.com/eminogrande/router/blob/402-v0.3.5/sidecars/nuri-embedder/embedder.py), `onnx-community/embeddinggemma-2-ONNX` | 512 numbers for the Auto scorer when the embedding stage runs |
| 📈 Hosted difficulty scorer | [XGBoost regressor v0.3.0](https://github.com/eminogrande/router/blob/402-v0.3.5/deploy/nuri/README.md) | Predicts difficulty. Auto combines the score with other routing signals to choose an eligible model. |

All local classifiers share the E5 encoder. Neither needs another language model download. Teaching the Inbox updates its classifier. Capability examples live in a separate file. The [Auto routing stages](https://github.com/eminogrande/router/blob/402-v0.3.5/README.md) can also resolve some requests with rules.

**Example** · “Can you read my notes?” can be labeled a question in the Inbox and a memory capability question by the second classifier. The answer describes access. “What seat do I prefer?” needs a separate, authorized lookup. The [six natural recall tests](WORKBOOK.md#local-capabilities) still fail. OptMem stores records. The scheduler keeps time. Neither is a prediction model.

## Current code

The [Pi 014](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md) report covers #25. This revision adds a name category, paired questions and [setup checks](SETUP.md). A fresh install also has [different defaults](../emin/config.json) from the [reported Pi profile](https://github.com/eminogrande/pi5-server/blob/main/configs/live/config.json).

```mermaid
flowchart TD
    WA["📨 WhatsApp"] -->|Voice| V["🎙️ LFM3 Audio"]
    WA -->|Text| T{"🍓 Typed control?"}
    T -->|Yes| D["🧰 Direct operation"]
    D --> Out["📤 Reply"]
    V --> J["📓 Chat job"]
    T -->|No| J
    J -->|Whole message| E["🧭 E5 embeddings"]
    J -->|Separate copy| S["✂️ Split by rules"]
    S -->|Fragments| E
    E -->|Message or question pair| C["🧮 Capability classifier"]
    E --> Settings["🗺️ Setup classifier"]
    Settings -->|Setup or retry| Menu
    C -->|Confident| Menu["🗒️ Enabled features"]
    Menu --> Out
    C -->|Chat or uncertain| L["💬 LFM3 chat"]
    L --> Out
    E -->|Fragments| Intent["🏷️ Inbox classifier"]
    Intent --> P["🗂️ Priority rules"]
    P --> I["📥 Inbox"]
    I -->|Teach| Intent
```

The diagram shows ordinary chat. Some voice replies use fixed wording before a model runs. Explicit text and local voice reads and optional [reflection](../emin/checkins.py#L111-L161) can access stored facts through separate paths. The local chat model receives an empty action set. Editing a style prompt cannot enable a tool.

### Where to change a behavior

| Behavior | What makes the decision | Source |
| --- | --- | --- |
| Typed requests, resets, paging, draft and note shortcuts | English and German strings and patterns. Some bypass inference entirely. | [WhatsApp intake](../emin/whatsapp.py#L142-L253) · [command routing](../emin/runtime.py#L28-L60) |
| Voice note | Audio model transcribes. Python limits duration, checks for explicit owner reads and otherwise uses chat. A voice note cannot invoke a typed command. | [Audio adapter and queue](../emin/voice.py#L105-L158) |
| Voice summary | Model usually supplies the topic. A template wraps it. Some memory, recap and capability replies supply a fixed topic or sentence. | [Editable frames](../emin/VOICE.md) · [exceptions](../emin/voice.py#L18-L60) · [tool topics](../emin/links.py) |
| Can I use this tool? | A learned [capability label](../scripts/decisions.py) or a constrained link request can select a directory read. Link syntax, follow-up guards and direct responses remain in code. A name match alone says nothing about access or availability. | [Matcher and fixed answers](../emin/links.py#L7) · [directory data](../emin/services.json) |
| Capability question | Examples train topic and language outputs. At least 0.45 and a 0.15 lead select a description. These are scores, not probabilities. Unknowns fall back to chat. | [Examples](../scripts/decision-seed.json) · [classifier](../scripts/decisions.py) · [rendering](../emin/features.py) · [wording](../emin/capabilities.json) |
| Ordinary chat | LFM3 generates wording. Python supplies a bounded recent history, local-only instructions, some fixed replies and checks for unsupported claims. | [WhatsApp prompt](../emin/WHATSAPP.md) · [local chat](../emin/agents.py#L376-L483) · [other modes](../emin/SOUL.md) |
| Short replies | Word count is a prompt preference. Code sets 96 generation tokens for local WhatsApp chat, validates voice fields and paginates replies. | [Generation](../emin/agents.py#L137-L159) · [bubble formatting](../emin/whatsapp.py#L276-L345) |
| Split and prioritise | Punctuation, phrases and exceptions split requests. Project keywords, urgency, importance and reversals are in Python. The separate rules-only label function is a comparison baseline. | [Split](../scripts/inbox.py#L10-L43) · [priority and grouping](../scripts/inbox.py#L64-L90) · [actual classifier path](../scripts/intent.py#L86-L97) |
| Decide intent | Exact known examples bypass prediction. Otherwise a learned classifier scores seven possible labels. It only proposes. | [Model and exact-match path](../scripts/intent.py#L36-L97) · [examples](../scripts/intent-seed.txt) · [seed cases](../scripts/inbox.json) |
| Teach vs feedback | Teach refits the intent classifier from local corrections. Exact text can also reuse project and priority. Chat feedback is logged separately. | [Board](../scripts/assistant.py#L38-L99) · [Teach UI](../scripts/inbox.html) · [chat feedback](../emin/whatsapp.py#L183-L193) |
| Saved notes vs task list | Typed personal notes call local OptMem directly even with automatic memory off. Recall uses literal search. Inbox reads up to eight unarchived tasks, including unreviewed proposals. | [Notes](../emin/agents.py#L313-L331) · [Inbox](../emin/whatsapp.py#L257-L265) · [agent memory switch](../emin/agents.py#L290-L310) |
| Return and daily check-ins | Preset holds hours, interval and wording. Python chooses eligible records, checks owner time and schedules delivery. Silence alone never triggers a return message. | [Preset](../emin/skills/reflection/SKILL.md) · [selection](../emin/checkins.py#L111-L190) · [schedule](../emin/checkins.py#L201) |
| Remote actions and money | Roles, permitted operations, wallet state, budget reservations and settlement are enforced in code. Actual connections depend on the active profile. | [Roles](../emin/agents.py#L91-L117) · [owner boundary](../emin/catalog.py#L39-L59) · [signing](../emin/pay.py#L87) · [ledger](../emin/store.py#L180) |

For local WhatsApp style, an existing `~/.emin/WHATSAPP.md` or `~/.emin/VOICE.md` takes precedence over its packaged default. [Setup](../emin/runtime.py#L13-L25) copies missing skills into the owner’s home. Check the installed reflection preset before assuming a repository edit took effect.

## How tool conversations work

- **Learned** · E5 and ridge regression classify wording. A supplied name only triggers the clarification after a tool question. A second mention of the same value gets a request for the service link. A new chat drops the reference. The assistant never registers a username here.
- **Fixed** · [The bridge](../emin/agents.py) checks the active configuration. [Link matching](../emin/links.py) accepts known endpoints and catalog labels. No approximate domain matches. [The question splitter](../scripts/inbox.py) can separate two short questions when whole-message classification abstains. For a confident leading capability followed by ordinary chat, only the second part needs generation. A prediction cannot start a worker, read personal notes or spend funds.
- **Editable** · Change [examples](../scripts/decision-seed.json), [public descriptions](../emin/services.json) or [short replies](../emin/capabilities.json) independently. Keep [test conversations](../scripts/tool-conversation.json) separate from training. The installer still needs an owner-controlled connection flow. [IBAN follow-up](https://github.com/eminogrande/agent-emin-de/issues/19)

## Budget instead of a permission prompt (session design)

*Status: a design agreed in the December 2026 session. It is not implemented, and it conflicts with a rule that is implemented.*

The session design replaces per-action permission prompts with a budget. The owner sets an amount and the agent spends it as it sees fit; a project manager receives $5 and hires three workers inside that amount. Nothing asks again for each call.

Enforcement would rest on the existing budget code: the cap lives in [`budgets`](../emin/store.py#L43), exhaustion raises at [store.py:127](../emin/store.py#L127), the cap is written at [store.py:184](../emin/store.py#L184) and read at [store.py:194](../emin/store.py#L194), an over-budget call is refused at [store.py:198](../emin/store.py#L198), and payment reserves before signing at [pay.py:172](../emin/pay.py#L172).

The conflict is recorded, not resolved. This contradicts the 2026-12-13 change in commit `75ac8ae`, which requires a direct wallet request before pairing, and open [issue 36](https://github.com/eminogrande/agent-emin-de/issues/36). Until the owner decides, the code rule stays: a direct owner request is still required to start pairing.

## No hard-coded rules

Hard-coded language rules become unmanageable, so every new fixed rule needs two things: a row in [Where to change a behavior](#where-to-change-a-behavior) and a changelog entry. The owner asked for a very short restatement of what was understood plus at most three next steps, and for a clickable map of every fixed rule.

## How learning works

1. **E5 embeds.** The frozen multilingual model converts each fragment into 384 numbers representing its meaning. It cannot schedule anything, authorize access or remember an owner's notes.
2. **A small local classifier decides a label.** A ridge classifier learns weights from examples and up to 256 recent corrections. For new text it chooses the highest score among task, idea, question, preference, hold, change and detail. There is no separate confidence rejection step here. Hold is one of the labels.
3. **The Inbox records a suggestion.** Teach gives corrected labels six times the training weight. Exact known text has a shortcut. Project and priority corrections apply directly to matching text. They do not currently train general project or priority predictors.

**Experimental** means the feature exists only in the [test runner](../scripts/assistant_check.py#L72-L112). With `--lookup`, a [single question](../scripts/assistant_check.py#L141-L143) is compared to [example sentences](../scripts/lookup-examples.json). The runner chooses among chat, notes, Inbox and reminders using E5 similarity. The minimum score of 0.85, lead of 0.02, sources and record selection are hand-set. This is separate from Teach. Two inappropriate reads in the [fresh challenge](ASSISTANT-RESULTS.md#fresh-challenge-after-tuning) show why it stays isolated.

The capability classifier has a different job. It learns from 244 examples at startup. A second set of weights uses those examples as negatives plus [227 setup and service examples](../scripts/status-seed.json). Both sets use the same vector. The two classifiers have different target sets. Try a confident setup or service label first, then use the general capability classifier if it abstains. Never compare raw scores across classifiers. [Trace a message](SETUP.md#one-message-on-the-pi). It has no exact-text shortcut and does not train from chat history or Inbox corrections. It can describe a feature, never read a record. The local speech and chat models remain unchanged.

## What is modular today?

| Boundary | State | What still ties it together |
| --- | --- | --- |
| 💬 Text and 🎙️ audio | Replaceable through compatible endpoints | Specific response formats, local-only checks and token limits live in the agent. |
| 🧭 E5 and 📥 Inbox | Separate local process with its own [HTTP interface](../scripts/assistant.py#L102) | They share the journal database. WhatsApp reads suggestion tables directly. The encoder, classifier and splitting logic ship together. |
| 🧠 OptMem | [Standalone command](../src/memo) with a local wrapper | The bridge and local CLI/MCP adapter know its output format. Hosted memory is another store. |
| 🪞 Reflection and ⏰ reminders | Editable preset and local timers | Both depend on WhatsApp tables and the poller. The reminder queue also has CLI and MCP access. Reflection remains internal. |
| 👛 Wallet, 🔀 Auto and 🧩 tools | Separate services and client modules | Provider selection, dispatch and worker prompts share [agents.py](../emin/agents.py#L506-L576). The [catalog](../emin/catalog.py#L17-L36) names specific operations. |
| 🧑‍💼 CEA and 📨 channel | Closely coupled | Chat knows about WhatsApp, drafts, photos, links and voice. Worker MCP support exists. The remote CEA shortcut accepts only configured read-only HTTP calls. |

## Recommended next design

Keep one small offline conversation model, short session context and a dispatcher. Keep the existing E5 classifier optional. Extend the classifier only after measuring when to ask for clarification, look something up or delegate. A label alone never authorizes a read or an action.

```mermaid
flowchart TD
    Input["📨 Text"] --> Chief["🧑‍💼 Local coordinator"]
    Voice["🎙️ Voice"] --> Chief
    Chief -->|Optional| Encoder["🧭 E5 embeddings"]
    Encoder --> Intent["🧮 Capability classifier"]
    Intent -->|Suggestion| Chief
    Chief -->|Available features only| Menu["🧰 Capability descriptions"]
    Chief -->|Conversation| Chat["💬 Local chat"]
    Chief -->|Requested operation| Gate{"🔑 Enabled and allowed?"}
    Gate -->|Local| Local["🔌 Local adapter"]
    Local --> Notes["🧠 OptMem"]
    Local --> Inbox["📥 Inbox"]
    Gate -->|Hosted| Wallet["👛 Wallet"]
    Wallet --> Pay["🔑 x402"]
    Pay --> HostNotes["🧠 Hosted OptMem"]
    Pay -.-> HostInbox["📥 Hosted Inbox, planned"]
    Gate -->|Unavailable or unclear| Clarify["💭 Explain or ask"]
```

**Next test** · Verify explicit reads across CLI and MCP with synthetic notes and tasks, then evaluate ambiguous requests without enabling speculative private reads. Keep owner checks, cancellation, budgets and receipts deterministic. Auto can choose the remote model once work is delegated.

[Issue 24](https://github.com/eminogrande/agent-emin-de/issues/24) tracks correct recall. [Issue 22](https://github.com/eminogrande/agent-emin-de/issues/22) tracks one reusable MCP interface per capability. One implementation can serve a direct offline call, an optional local MCP process and a hosted endpoint. Avoid a permanent server per feature on the Pi.
