# Test a conversation

[Actual replies](ASSISTANT-RESULTS.md) · [Tool map](ASSISTANT-MAP.md) · [Suggest a case](https://github.com/eminogrande/agent-emin-de/issues/new?title=Conversation%20test%20suggestion&body=Prompt%20or%20voice%20transcript%3A%0A%0AFollow-up%3A%0A%0AExpected%20reply%3A%0A%0AMust%20never%20happen%3A%0A)

## Add a prompt

1. Open [assistant-cases.json](../scripts/assistant-cases.json) and click the pencil. Give each conversation its own name. Each starts with empty temporary state. Put related turns together. Use made-up names and facts.
2. Add the expected words and anything the assistant must avoid. Save on a branch and open a pull request. A suggestion issue also works. Never paste real chat logs, credentials, private notes or raw recordings.
3. Read the actual replies. Check meaning, grounding, tone, corrections and side effects even when the words match.

```json
{
  "tea": [
    {"text":"Remember this: I take mint tea without sugar.", "via":"optmem"},
    {"text":"start a new chat", "expect":"fresh"},
    {"voice":"How do I take my tea?", "expect":["mint","without sugar"], "avoid":"honey"}
  ]
}
```

Each turn has one input. Use `text` for a typed message, `voice` for a transcript, or `tick` for seconds from scenario start at delivery. The clock check exercises the real reminder queue with a fake sender. Defaults require a reply. Use `silent:true` to catch duplicates. `expect` matches all terms, `any` at least one, `avoid` none. Matches ignore case. `via` checks which path answered. `bubbles` checks count. `label` checks a proposed intent. `tasks` counts task labels. `teach` simulates reviewing the latest suggestion as a task with priority now or plan. `archive` archives a matching item before the turn.

## Capability checks

Use the installed E5 Python interpreter. Set PORT to the active loopback LFM chat port. These commands use synthetic cases. A nonzero exit indicates misses that need review.

```sh
PY="$HOME/.local/share/emin-e5/bin/python"
"$PY" -m scripts.decisions
"$PY" -m scripts.decisions --holdout
"$PY" -m scripts.decisions --fresh
"$PY" -m scripts.decisions --challenge
"$PY" -m scripts.assistant_check --port "$PORT" --cases scripts/tool-conversation.json
"$PY" -m scripts.assistant_check --port "$PORT" --cases scripts/setup-cases.json
"$PY" -m scripts.assistant_check --port "$PORT" --directory
"$PY" -m scripts.assistant_check --port "$PORT" --cases scripts/capability-pairs.json
"$PY" -m scripts.assistant_check --port "$PORT" --cases scripts/connection-cases.json
"$PY" -m scripts.voice_check --port "$PORT"
python3 scripts/check-hub-gates.py
```

[Setup cases](../scripts/setup-cases.json) cover local model selection, payment capability, retrying a service, explaining what it does and switching subjects. The test home deliberately disables the speech decoder and accepts transcripts as inputs. Check actual audio separately. The directory suite tests each entry by link and by name, then follows up in each conversation.

[Tool conversations](../scripts/tool-conversation.json) cover name corrections, lookalikes, changing topic and reset. `answer_only: true` scores the answer separately from a verified voice preview. Short single-word terms must match whole words. Silence is a JSON boolean. Review meaning even when automatic checks pass.

Edit [tool](../scripts/decision-seed.json) and [setup examples](../scripts/status-seed.json) separately from [calibration](../scripts/decision-check.json), [older holdout](../scripts/decision-holdout.json), [earlier questions](../scripts/decision-fresh.json), [challenge prompts](../scripts/decision-challenge.json) and [conversation tests](../scripts/connection-cases.json). Replace a holdout when using its answers to tune. The last command is a separate online check. It requests unsigned quotes and never signs a payment. All other commands use local models. See the [workbook](WORKBOOK.md#local-capabilities).

## Replay on the Pi

Use the existing [Pi setup](PI-ASSISTANT.md) and local model port. Run one at a time when the shared model is idle. No service restart or pairing. The harness prints JSON lines. A nonzero exit means a miss or an error. Keep both. No automatic deployment or live reads from the owner's home.

```sh
PY="$HOME/.local/share/emin-e5/bin/python"
"$PY" -m scripts.assistant --check
"$PY" -m scripts.assistant_check --port 9933
"$PY" -m scripts.assistant_check --port 9933 --directory
"$PY" -m scripts.assistant_check --port 9933 --cases scripts/capability-pairs.json
"$PY" -m scripts.assistant_check --port 9933 --lookup
"$PY" -m scripts.assistant_check --port 9933 --lookup --cases scripts/lookup-controls.json
"$PY" -m scripts.assistant_check --port 9933 --lookup --cases scripts/lookup-challenge.json
```

Independent online checks from a development host use public HTTP requests. The first checks registration, free chat, the hub and unsigned prices. The second requests only the operation lists of eleven named MCP endpoints.

```sh
python3 scripts/check-services.py
python3 scripts/check-services.py --inventory
```

## What to improve

[Capability pairs](../scripts/capability-pairs.json) ask equivalent questions in fresh sessions under the local profile. Check whether the answer stays true when the path changes between a built-in reply and a model. The wording checks are specific to this profile. [See results](WORKBOOK.md#capability-pairs).

Keep the [control cases](../scripts/lookup-controls.json) and [challenge](../scripts/lookup-challenge.json) as regressions. The first version used [sample questions](../scripts/lookup-examples.json) and similarity. A score cannot establish permission. Test fresh requests for capability information, refusal to read, missing data, unrelated questions, several competing notes and multiple tasks. Count records supplied to the model even when its answer hides them.

[Coach examples](../scripts/coach-examples.jsonl) are a separate collection of synthetic prompt, preferred reply, intent and effect pairs. Add approved rewrites there using different facts and wording. Keep unseen conversations out of training. No automatic training or copying of owner history. See [fine-tuning plan](https://github.com/eminogrande/agent-emin-de/issues/4).

Also available · [short phone cases](../scripts/phone_cases.json), [voice replay](../scripts/voice_check.py), [E5 development](../scripts/intent-check.json), [E5 unseen](../scripts/intent-unseen.json).
