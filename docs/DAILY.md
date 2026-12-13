# Daily check-ins

The local WhatsApp assistant preset runs after a successful poll. It uses the existing SQLite state and message queue. No new daemon, model prompt, payment or remote tool is required. Only the paired owner receives messages.

## First use

Type `check-ins in Africa/Dar_es_Salaam` or `check-ins in Europe/Berlin` to select local time. Before this the Pi clock sets the time zone. Each owner profile uses one zone. This setting follows daylight saving changes. It does not track your phone's location.

- 8 am. Up to four bubbles. A greeting, the latest explicit plan for today, a reviewed Inbox task, then the next reminder or a work status if there is room. With nothing on file the assistant asks what matters today.
- 8 pm. Two questions about today and tomorrow. Type `diary: the long ride felt good` to save a dated personal note, or `tomorrow: call Lina about the train` to save a plan for the morning. Use one short text per note. The existing note limit is 240 bytes including the date and label. The morning only reads matching plan notes. It never recites the diary. Ordinary replies and voice notes remain chat. Use `recall: ride` to look up a saved note.
- After ten hours without an incoming owner message. At most one daytime nudge between 10 am and 7 pm, once per quiet stretch and at least 24 hours apart. Only an unarchived task you marked now or plan in the Inbox qualifies. Now comes first, then the newest. No repeat of the same morning task. No new work starts.

Type `what other unfinished business do we have?` to see the Inbox task list. Type `pause check-ins`, `resume check-ins`, `stop evening check-ins` or `resume idle check-ins`. Ordinary reminders run independently. Chat resets leave plans and schedules intact.

## Recovery

A morning or evening can catch up within two hours of its due time. The date and outgoing bubbles commit together. Unsent check-in bubbles expire after one hour, upon an owner change or when paused. If delivery is uncertain the bridge records it and does not retry automatically. Check the outbox before intervening. A lost network or a stopped bridge can cause skipped messages.

## Rehearsal

From the agent checkout on the Pi, use the same Python environment as the Inbox.

```bash
~/.local/share/emin-e5/bin/python -m scripts.day_check --port 9933
```

Only the existing loopback text model is contacted. The test uses temporary data, local E5, OptMem and a simulated day. It opens a fresh store on the same database at morning time. No phone, real notes, wallet or live clock settings are touched. After deployment, verify the real timezone, morning delivery, evening reply and pause on the owner's phone. Record only synthetic examples in public reports.
