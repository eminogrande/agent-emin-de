# How the assistant works

[Pi status](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md) records what is installed. A merged change still needs to reach the Pi. The two diagrams separate the local profile from optional services.

## The Pi and the owner

```mermaid
flowchart TD
    Me["You on WhatsApp"] --> WA["Owner's WhatsApp bridge"]
    WA -->|Voice note| Speech["LFM3 Audio"]
    Speech -->|Transcript as chat| Jobs["Local journal and queues"]
    WA -->|Chat or caption| Jobs
    WA -->|Typed note or recall| Notes["Personal OptMem notes"]
    WA -->|Typed reminder| Clock["Reminder timer"]
    WA -->|Explicit blog draft after update| Draft["Local writing queue"]
    Jobs --> CEA["Chief executive agent"]
    Jobs --> E5["E5 and intent classifier"]
    E5 -->|Proposals| Board["Inbox on the Mac via local tunnel"]
    Board -->|Teach| E5
    Style["Short chat instructions and recent excerpts"] --> CEA
    CEA -->|Conversation| Model["Local LFM3 1.7B"]
    Draft -->|Transcript only| Model
    Model --> Results["Stored results"]
    CEA -->|Pending work notice| Results
    Results --> Out["WhatsApp replies"]
    Notes --> Out
    Clock --> Out
    Out --> Me
```

- Text and voice share the conversation. Only typed owner commands can create reminders or durable notes. The transcript of a voice note cannot silently execute a command.
- Local chat uses WHATSAPP.md and up to four recent excerpts of 320 characters each. The default generation limit is 96 tokens. The bridge removes common formatting and long dashes from ordinary prose, preserves links and sends up to four bubbles. Say `more` for the next page. Say `Show me the full text` for the stored answer. Neither extends a model cutoff.
- The Inbox records suggestions independently. A preference can get a natural reply without an automatic memory write. The complete request goes to chat immediately. An incorrect label cannot suppress the answer. No task starts just because E5 classified it.
- `/new` starts a fresh conversation. The journal, saved notes, reminders and Inbox persist. Earlier replies and drafts stop appearing through the chat shortcuts. `/feedback` records a private correction. Teach changes the local classifier. Neither retrains LFM3.
- Explicit drafts use the existing local queue and the same model slot. Chat can still wait for the model during generation. The local journal holds both source and result. No blog text goes to Auto, GitHub or OptMem automatically.

## When delegation is enabled

```mermaid
flowchart TD
    Owner["You"] --> Chief["CEA keeps the conversation"]
    Chief -->|Short lookup| Read["Configured read-only tool"]
    Chief -->|Brief and limits| Queue["Durable project jobs"]
    Chief -->|Pause, steer or stop| Queue
    Queue --> PM["Project manager"]
    PM --> Workers["Workers"]
    Workers -->|Evidence| PM
    PM -->|Outcome and blocker| Journal["Stored report"]
    Journal -->|Short page| Owner
    Chief -.->|Hosted chat| Auto["Auto chooses remote inference"]
    PM --> Auto
    Workers --> Auto
    Workers --> Tools["Find and use enabled tools"]
    Tools --> Hub["Memory, tasks and configured connectors"]
    Tools --> Extra["Optional external directory or MCP"]
    Wallet["One paired owner wallet"] -->|Paid inference| Auto
    Wallet -->|Paid operations| Tools
    Owner --> Private["Owner tools for vault, browser and mailbox keys"]
    Hub -.->|Future file and PR connector| GitHub["Selected GitHub repositories"]
```

The hosted path is optional. The owner wallet handles payments outside the prompt. Skills explain how to use tools. First-party secret-bearing results stay on the owner side. The base hub GitHub connector covers account connection, repositories and issues. The optional [Orb review](https://github.com/nuri-com/paymentrequired-tools/pull/6) reads one configured file on the hub and passes it to a disposable cloud sandbox without GitHub credentials. It needs a separate deployment and provider access. File editing, opening PRs and running repository checks need a separate implementation. Keep repository credentials out of chat.

## First useful test

1. Type `Draft a blog post: I tested a tiny assistant. I wanted one thought per message. The first version spoke for too long. I am still testing it.` Or type `Blogentwurf: …` in German. Use a short transcript in the same message.
2. Wait for the private draft notice. Type `Show me the full draft` or `Zeig mir den ganzen Entwurf`. Check facts, tone and omissions. A failed generation must never look like a completed post.
3. In a separate local checkout of [emin.de](https://github.com/eminogrande/emin-de), run `npm run new -- --lang en --category agents-ai --format note --author emin "Your title"`. Use the site's own metadata and voice checks. Keep the transcript private, `draft: true` and `reviewed_by_human: false`. Mark AI assistance. Run `python3 plugins/check_draft.py PATH_TO_DRAFT PATH_TO_LOCAL_TRANSCRIPT` and `npm run check`. This step is manual today. A public draft PR exposes its content even if the site skips it.
4. Future GitHub test: scope access to one repository, propose one new post, run its tests, review the diff, then decide whether to publish. Repeat on a private test repository before enabling coding work.

## What to measure

Compare fresh English and German prompts and a conversation with corrections. Check time to first useful reply, unwanted actions, grounded facts, unfinished generations, bubbles, output tokens and owner feedback. For short style, collect pairs of the actual answer and the owner's preferred rewrite. Keep raw chats private. Evaluate on new prompts. Only retire E5 after a combined model also matches intent quality, interruption handling and latency on the same Pi.
