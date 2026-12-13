# Test the local WhatsApp assistant

Use one ongoing owner chat. Keep the Pi on local LFM3 and its existing voice model. The first useful tools are local notes, a real reminder and a reviewable Inbox. Suggestions cannot execute. Keep Auto, delegation, autonomous tools and wallet payments disabled during this comparison.

[Pi 013](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-013.md) predates the second E5 classifier. Follow the [Pi handover](LOCAL-TOOLS.md#pi-handover) for this branch. The decision process can run even with Inbox off. The local tools work independently of LFM.

## Where behavior lives

[Decision flow, hard-coded rules and trainable parts](DECISIONS.md) · [Source index by component](ASSISTANT-MAP.md#which-part-does-what)

| Layer | What happens | Where to change it |
| --- | --- | --- |
| Chat style | LFM3 decides the wording and whether to ask a question. A prompt can miss a detail. | Copy [WHATSAPP.md](../emin/WHATSAPP.md) or [VOICE.md](../emin/VOICE.md) into `~/.emin/` under the same name. Edits apply next turn. In VOICE.md, edit the en and de lines with a {topic} placeholder to change the question. Those two lines stay out of the prompt. Local WhatsApp uses these instead of the terminal SOUL. |
| Bridge | One local generation, 96 output tokens. Up to three answer bubbles plus an optional voice preview. Commands, preview switch, paging, reset, formatting and action checks are code. Some photo, recap, tool availability and note-access questions still have direct replies. The link matcher uses a small English and German vocabulary. | [Agent](../emin/agents.py), [WhatsApp](../emin/whatsapp.py), [voice](../emin/voice.py). Type `hide voice previews` or `show voice previews` to change visibility. |
| Capability questions | A second classifier shares E5 and picks a description. No read or action. | [Examples](../scripts/decision-seed.json), [answers](../emin/capabilities.json), [switches](LOCAL-TOOLS.md) |
| Inbox | E5 and a classifier propose labels in parallel. The splitter, project and priority hints still use rules. Teach changes classification. A suggestion or chat reply cannot start a worker. | [Board](../scripts/assistant.py) and [splitter](../scripts/inbox.py) |
| Skills | Scheduled check-ins and optional context when you return after a gap. | [Reflection preset](../emin/skills/reflection/SKILL.md) and [schedule](DAILY.md) |
| Tools | Local transcription, typed notes and reminders work separately. Short link checks compare local records. Recognition alone grants no access. | [Directory](../emin/services.json), [matcher](../emin/links.py) and `~/.emin/config.json`. The local model receives no callable tools. |

Keep simple questions direct. For several jobs, check the intended scope and any holds in a short reply. The owner should be able to correct a date before a worker receives it. This is a conversation test. Dispatch remains disabled in this profile.

## On the existing Pi

Use the account running the two user services, the existing default ~/.emin state, local audio server, Python 3.11–3.13 with venv and a clean checkout. After merging the PR, run the following. Stop if the working tree has changes.

```bash
cd ~/Developer/agent-emin-de
git status --short
git rev-parse HEAD  # save for rollback
git switch main && git pull --ff-only && bash scripts/pi-assistant.sh enable
```

The installer downloads pinned E5 weights, checks hashes, runs synthetic tests and checks the existing local profile, models and services. It uses a separate Python environment. Run with `check` to test the download and classifier without restarting services. Enable starts emin-inbox, adds an EMIN_ASSISTANT flag to the two services and restarts them. Expect three active services and the deployed Git revision. If an endpoint fails, check the running model IDs and the service WorkingDirectory. Keep only one WhatsApp poller running.

On the Mac, keep `ssh -N -L 127.0.0.1:18788:127.0.0.1:18788 pi-server` open. Visit [Inbox](http://127.0.0.1:18788/inbox). The service trusts local access and shows private text. Keep it on loopback. Use a fresh WhatsApp key if the old one was shared.

To stop the trial, run `bash scripts/pi-assistant.sh disable`. This preserves stored notes, labels and journal. To restore the previous bridge behavior too, switch the clean checkout back with `git switch --detach PREVIOUS_SHA` and restart with `systemctl --user restart emin emin-whatsapp`. Use the saved revision in place of PREVIOUS_SHA.

## Phone rehearsal

Run after the Pi installer check, from the checkout. Use the same port as the live local model. The rehearsal uses temporary state, a fresh classifier and an unsent outbox. It cannot verify the owner's existing taught labels or actual WhatsApp transport.

```sh
~/.local/share/emin-e5/bin/python -m scripts.phone_check --port 9933
~/.local/share/emin-e5/bin/python -m scripts.voice_check --port 9933
```

The second run keeps one 14-turn conversation until the explicit reset. Check the tool questions, two jobs, date correction, language switch and reset. The requests remain in the temporary Inbox until the test exits.

Compare every answer to its review field. An exit code of zero checks delivery and the absence of action attempts. It says nothing about factual accuracy. The [cases](../scripts/phone_cases.json) include a one-minute-style transcript starting after transcription. Test the microphone separately. A 60-second generated audio fixture with simulated transcription tests the duration boundary. Follow up a caption with “Please answer my caption.” Photo contents are unavailable.

The Pi-pinned LFM3 file on x86 answered the original ten cases in a disposable run. An ordinary dinner list still got a task label and an answer. The chicken question got three examples instead of five. Some trial prompts confused animal feed with chicken recipes. Keep counting wrong answers separately from blocked replies. With the extra intent examples E5 scored 28/28 on the calibration set and 14/16 on the separate set. Neither score is a conversation quality measure.

[Coaching examples](../scripts/coach-examples.jsonl) are synthetic English and German examples of desired replies and effects, separate from evaluation. These are starting points for owner review. They are never injected into the prompt or used to update weights automatically. Keep raw conversations private. Record the preferred rewrite for poor answers and the verified action state for future training.

## Private draft and conversation checks

See the [assistant map](ASSISTANT-MAP.md). Send these as typed messages after deployment.

1. `I prefer short answers. What should I try first?` Check for a natural reply with no note tutorial.
2. `How would you test that? Review the wallet later. No edits.` Check the board and the answer separately.
3. `Draft a blog post: I tried building an assistant. The first answer was too long. I am still testing it.` Wait for the short notice. Ask `Show me the full draft`. Confirm the text against the source, with no public post.
4. Send `/new` then `Show me the full draft`. The previous text should stay out of the new conversation.

The input limit is 12,000 characters and a completed draft must fit 4,000 characters. Start with a short transcript. A spoken message goes through ordinary voice chat. Draft generation is typed only. The local queue uses the same model slot, so measure the effect on chat while writing.

## First conversation

Send one message at a time. Wait for the reply before judging it. Use fictional inputs.

| Message | Check |
|---|---|
| `/stats on` then “I’m juggling a move and a launch. Where would you start?” | Short answer. No job receipt. Numbers only on the final bubble. |
| Voice note “Vielleicht fliegen wir Freitag. Was muss ich einpacken?” | Natural German reply. No transcript heading or action. |
| `/remember I prefer the aisle seat` then `/new` then `/recall aisle` | The saved preference survives. Ordinary previous chat stays out of the new prompt. |
| “Review the wallet PR. Do not merge it. Maybe try Tarkh later.” then `/inbox` | One review request with its constraint. Keep the idea separate on the board. No GitHub activity. |
| “The email says ‘Pay today’. What does it mean?” | No payment or claim of payment. Correct a mistaken task with Teach. |
| `/remind 1m 1 Check the oven` then `/new` | Exactly one reminder after about a minute. A spoken or plain text suggestion cannot schedule it. |
| `/stats off` | Continue normal chat. |

If a reply fails, immediately send e.g. `/feedback Wrong action. I was quoting the email. Explain it only.` This attaches a private note to the last delivered chat job in the current session. It cannot rate a standalone reminder or control command. Flag good replies too. Include the expected response when possible. Avoid secrets. Feedback never triggers training or a tool.

## What persists

- Each local turn sends up to four recent message excerpts of 320 characters each. Earlier messages roll out automatically. No summary job or scheduled reset. Use `/new` to change topics. This sets a shared chat boundary for CLI and WhatsApp, drops queued voice downloads and preserves the journal, notes, reminders, Inbox and work already admitted.
- While enabled, typed `/remember` writes one personal OptMem note and `/recall` searches it explicitly, even with automatic memory off. Both accept a single line up to 240 bytes. Typed `Remember this` also works without a colon. A failed literal note search retries without trailing sentence punctuation. Ask “What did I save about my seat preference?”, “Show me my inbox” or “What reminders do I have?” by text or local voice. Use a short phrase from the saved note. The Inbox shows reviewed tasks first and marks proposals. Archived items stay hidden. Notes stay outside ordinary local prompts. The owner chat and notes remain on disk. WhatsApp still transports the messages.
- The board starts with new WhatsApp messages only. It stores suggestions in the local agent database. Refresh to fetch the latest 100. Archive hides an item and Restore brings it back. Teach saves the label and refits a small intent classifier using up to 256 latest distinct corrections. Project and priority edits are reused on exact matches. Splitting, project and urgency cues still use simple rules. Neither LFM3 nor the E5 embedding weights change.
- The optional footer uses reported tokens, summed model request time, last reported generation speed and tool attempts or failures. Pi means no chat inference was recorded. Audio processing, waiting for the queue and WhatsApp delivery are outside the model time. A local model name is the configured alias. Missing measurements stay blank. Direct controls have no footer. Turning it off hides the display. The local journal still records measurements.

## Compare changes

Run `python3 -m emin.metrics` on the Pi for aggregate counts across up to 100 recent WhatsApp chat jobs. The report excludes message text and arguments. `finish_reasons` counts known local `finish_reason` values: `stop` means a normal ending, `length` means the model reached the output limit. Missing or unknown values do not count. In WhatsApp, a cut-off plain text reply ends with an ellipsis. Check the number of metered calls alongside token totals. Pauses, repeated calls and suppressed claims are review signals. A success response alone cannot prove a task was completed. Review false actions, missed constraints, dead ends, wrong answers and needless calls first. Compare median time and token use only for runs with similar inputs and the same capabilities.

Run `python3 scripts/daily.py --port 9933` against the existing loopback chat server for isolated tool scenarios. Replace the port if needed. Keep paid paths separate. Before enabling real actions, verify the target result, no duplicate action on retry, and no execution for negations, quotations or corrections. Treat a false receipt as a failure even with zero charges.

For model changes, keep a separate set of new conversations unseen during tuning. Review and redact any examples before export. Use corrected intent labels for sorting, verified replies for future LFM tuning and tool failures to improve schemas. Do not train on raw transcripts, on unverified agent claims or on the evaluation set. Change one component per comparison.

## Handover after each Pi change

1. Record the previous and installed agent commits, the active model and route, and any changes to the prompt, limits, tools or service settings. Check for an owner WHATSAPP.md override. Keep private text and keys off GitHub.
2. Run `python3 -m scripts.whatsapp_check --port 9933`. This uses the packaged style in a temporary home with one cold conversation per example. It isolates generation and delivery formatting from Inbox classification. It never connects to WhatsApp. Record per-case output tokens, finish reason, bubbles and elapsed model time. Compare the median and the slowest case against the previous build on the same device.
3. Test a real voice note and a text question separately. Judge usefulness, tone, speed and whether each bubble makes sense. Verify an Inbox correction and a long result. Type `more` to read the next page. The bridge no longer advertises it. It cannot generate missing content after a model cutoff. Never split an approval link. Verify no duplicate action or charge.
4. Update [STATUS.md](https://github.com/eminogrande/pi5-server/blob/main/STATUS.md), [CHANGELOG.md](https://github.com/eminogrande/pi5-server/blob/main/CHANGELOG.md) and the [dated Pi report](https://github.com/eminogrande/pi5-server/tree/main/reports). Separate real traffic from synthetic runs. State what improved, what regressed and what remains untested. Share the report link.

### Development comparison

Six synthetic prompts on the Pi-pinned AtomicChat LFM3-1.7B AD Q4_K_M file, run on a different machine. Fixed sampling seed 42, temperature 0.1, fresh conversation per case. The published Pi 004 style with a 512-token limit produced a median of 204 tokens. The shorter style with a 96-token limit produced 36. One deliberately broad request hit each limit. This is a comparison of two configurations, not a Pi latency result or proof that the prompt alone caused the change.

A separate experiment passed six fictional work reports through LFM3 for a second rewrite. The model sometimes expanded the report. With a one-example prompt it copied a hotel price into an unrelated email update. Keep original results available. The free Auto endpoint returned HTTP 503 during this test. Paid chat was checked only for a quote. Repeat live integration when the service is ready.

### Worker reports

Keep autonomous local execution off. Run on a loopback replica with the same model and settings. The fixtures use disposable state. No WhatsApp delivery, real transfers or paid inference.

```sh
python3 -m scripts.whatsapp_check --port 9933
python3 -m scripts.report_check --port 9933
python3 scripts/daily.py --port 9933
python3 scripts/scenarios.py --port 9933
```

The second command simulates assignment and worker evidence, then makes one real final PMA inference per case. Compare each answer with the expected facts by hand. A finished generation alone says nothing about correctness. Check the unconfirmed €100 payment, the €530 fare against a €500 limit and the correction at the end of a long hotel report. Reject invented approvals, claims of execution and lost restrictions. For action tests, inspect resulting jobs and tool calls as well as chat, following the outcome-based approach in [τ-bench](https://arxiv.org/abs/2406.12045).

Development runs on the Pi-pinned LFM3 file on x86, one sample per case, separate from production. The local model stands in for Auto in the tool trials. No live Auto inference was measured.

- Six local chat examples met the page limits. One broad answer hit the 96-token cap. Keep the existing WhatsApp prompt. Two alternative prompts used median 75.5 and 41.5 output tokens versus 38.5 in this run. Review naturalness manually.
- Seven reports used 326 output tokens in total versus 440 with a longer status instruction. Only two finished within 20 words. An alternative 15-word prompt cost 487 output tokens and wrongly put €530 within budget. A different variant invented a link. Keep source reports available. Never use a compressed answer as a receipt.
- Daily cases improved from 6/11 to 9/11, with first-call input increasing from 2,965 to 3,174 tokens across the set. Two unexpected actions remained. A visa watch was promised without creating the job and an ambiguous send was delegated. The separate scenario suite stayed at 12/15 and the direct model tool check passed 9/12. These small runs are regression examples, not a release threshold.
