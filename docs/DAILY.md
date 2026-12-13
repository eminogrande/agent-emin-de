# Daily check-ins

After a break, wait for the owner. Elapsed time alone never sends a message. The two scheduled check-ins are independent.

## Returning to chat

After ten hours without an incoming owner message, the next ordinary text or transcribed voice message can use one extra piece of context in the existing local reply. The assistant checks the newest unarchived task the owner marked now or plan, the latest WhatsApp work project and state, and today's explicit OptMem plan if a time zone is set. Each excerpt is capped at 90 characters. The ordinary chat history stays bounded. A greeting can pick up a loose end. An unrelated question should get a direct answer. The model chooses the words.

Only a unique message from the paired owner counts. A command or picture ends the gap without a follow-up. No new work, additional model call, payment or remote tool. A new chat clears chat history and preserves the Inbox and saved plans.

## Timed check-ins

Type `check-ins in <IANA zone>` with your chosen zone. No city or device clock is assumed. The setting follows daylight saving changes. When travelling, choose a new zone in the same way. Without a zone, scheduled messages stay off and dated notes need a zone before saving. If asked for a time zone, set it and repeat the note.

- 8 am. Up to four bubbles. A greeting, the latest explicit plan for today, a reviewed Inbox task, then the next reminder or a work status if there is room. With nothing on file the assistant asks what matters today.
- 8 pm. Two questions about today and tomorrow. Type `diary: the long ride felt good` to save a dated personal note, or `tomorrow: call Lina about the train` to save a plan for the morning. Use one short text per note. The existing note limit is 240 bytes including the date and label. The morning only reads matching plan notes. It never recites the diary. Ordinary replies and voice notes remain chat. Use `recall: ride` to look up a saved note.

Type `what other unfinished business do we have?` to see the Inbox task list. Type `pause check-ins`, `resume check-ins`, `stop evening check-ins` or `stop return check-ins`. Ordinary reminders run independently.

## Customize

The agent copies [the preset](../emin/skills/reflection/SKILL.md) to `$EMIN_HOME/skills/reflection/SKILL.md` on first setup. Local edits survive updates. Keep one field per line. Change the gap in hours, the morning and evening clock hours, the return prompt or the scheduled wording. Only the return instruction goes to the model, and only when there is relevant stored context. The morning and evening use templates without a model. Keep their placeholders. A missing or invalid preset disables new check-ins. The local bridge handles message identity, clock checks, reads and delivery.

## Recovery

A morning or evening can catch up within two hours of its due time. The date and outgoing bubbles commit together. Unsent check-in bubbles expire after one hour, upon an owner change or when paused. A retryable response after a pause also checks the current mute setting. A delivered brief keeps the previous answer in the next prompt. If delivery is uncertain the bridge records it and does not retry automatically. Check the outbox before intervening. A lost network or a stopped bridge can cause skipped messages.

## Rehearsal

From the agent checkout on the Pi, use the same Python environment as the Inbox.

```bash
~/.local/share/emin-e5/bin/python -m scripts.day_check --port 9933
```

Only the existing loopback text model is contacted. The test uses temporary data, local E5, OptMem and a simulated day. It opens a fresh store on the same database at morning time. No phone, real notes, wallet or live clock settings are touched. After deployment, let the owner choose their time zone and verify morning delivery, evening reply, return and pause on the phone. Record only synthetic examples in public reports.
