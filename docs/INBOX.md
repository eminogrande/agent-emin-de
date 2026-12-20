# Inbox · agent experience trial

For persistent sorting of new WhatsApp messages, use the [Pi assistant](PI-ASSISTANT.md). The original practice page below stays disposable.

The owner can think aloud without starting work. A message may contain an idea, a question, a request, a correction and a constraint. Try them together. This preview only sorts text. Even a mistaken task suggestion cannot dispatch a worker, write a note, contact Auto or spend money.

## Try your own messages

In a separate Pi checkout with the existing LFM3 service on 9933, start the trial on a free port. Leave WhatsApp and the earlier trial alone.

```sh
python3 scripts/scenarios.py --web --port 9933 --web-port 18788
```

On the Mac, keep this tunnel open.

```sh
ssh -N -L 127.0.0.1:18788:127.0.0.1:18788 pi-server
```

Open [Inbox](http://127.0.0.1:18788/inbox). Select **Try an example**, then replace it with a new message. Use **Sort message**. Correct the type, project or priority on any card. These manual changes only affect this view. Editing the source, clearing or reloading discards the preview. No live data is loaded. The existing practice chat is a separate page.

## What success looks like

| Owner story | Expected behavior |
| --- | --- |
| I wonder about a trip, then ask for a reminder to call my mother | Propose one reminder. No flight search. |
| I ask for a wallet review and say to report bugs only and never merge | Keep all three sentences in one brief. |
| I mention two projects in one breath | Split independent requests. Keep comparisons together. |
| I say to stop only the wallet review in German | Suggest a change to Wallet. Leave Auto alone. |
| I quote a hotel asking for payment or ask how a transfer works | Keep quotes as data. No proposed payment or delegated job. |
| I withdraw the last request | Place it on hold. Preserve the original text for review. |

## Who decides what

- **Inbox** proposes the owner's intent, project, urgency and importance. Simple local rules preserve source text. Explicit urgency moves a task up. Low priority must be signaled. Other tasks default to Schedule. Sample project aliases are editable in the view. These are guesses. Unknown requests stay on hold. A priority never grants permission.
- **Method (session design).** The Inbox's named method is the Eisenhower matrix. Important and urgent is executed immediately. Important and not urgent is scheduled. Less important and urgent is delegated cheaply. Less important and not urgent goes to a backlog or is discarded. Difficulty is a second dimension on top: 1–2 goes to the local model, 3–4 to a cheap Auto model, 5–7 to a strong Auto model, 8–10 to a project manager with several workers. These thresholds are proposed starting points to calibrate by testing, not measured values.
- **Auto** already has [a scorer](https://github.com/eminogrande/router/blob/e518171b81f98e09a6898d13981985530d83a6dc/sidecars/nuri-scorer/scorer.py#L734-L781) that uses rules and, when available, embeddings and a difficulty model to rank eligible models. The Inbox does not score difficulty. A future dispatcher would send only a ready brief, its constraints and the context needed for that job. Draft ideas and sensitive unrelated text stay local.
- **Next experiment** for long, ambiguous messages is an optional planning call to a self-hosted model, without tools. Compare proposed source spans against unseen owner examples. Return the proposals to the Inbox for review. The existing difficulty predictor scores a request and cannot supply that split on its own.

## Repeat the comparison

```sh
python3 scripts/inbox.py
python3 scripts/inbox.py --port 9933
```

The first command runs the rules offline. The second sends one request per [synthetic message](../scripts/inbox.json) to the loopback model using JSON schema output, temperature zero and no tools. It requires a compatible server. Both use the same clause boundaries, project hints and reversal handling. A constraint tagged `detail` stays with the preceding item. A malformed output fails without retry. No changes to ordinary chat prompts.

Each line gives the expected labels, proposed cards, latency and reported token use. The last line counts exact label sequences, errors and cases with an unexpected task, preference or change proposal. A nonzero exit indicates missed cases. Score labels separately from project and priority quality, which have additional unit checks. No real actions or payments are tested here.

The 32 regression examples shaped the rules. A perfect replay does not predict accuracy on fresh dictation. Commas, shared conditions, indirect requests, topic changes and cross-message corrections can still fool the sorter. Try unseen English and German requests before modifying any rule. Record misses before a fix. Keep this separate from Pi 002, daily trials and live approval to run jobs.
