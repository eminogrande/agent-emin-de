# Assistant rehearsal · 13 December 2026

[Change the prompts](../scripts/assistant-cases.json) · [How to rerun](ASSISTANT-TESTS.md) · [Components and live probes](ASSISTANT-MAP.md)

**Keep automatic lookup off.** Six rehearsed questions recovered the right fact. On new wording both positive lookups failed and two unrelated questions brought private task data into the model context. Both replies omitted that data. The read itself was a failure. All records here are synthetic.

## What worked

| Same 35 turns, one run each | Passed | Six natural recall questions |
| --- | --- | --- |
| [Pi 012 code](https://github.com/eminogrande/agent-emin-de/commit/1eaf1b9ef37e8d767b5c16bb2f583705db313536) | 23 | 0 |
| [PR 20](https://github.com/eminogrande/agent-emin-de/commit/79fdc06fb2b99b9a0e4860c965f667a2daeb763b) | 27 | 0 |
| PR 20 plus experimental lookup, 0.01 margin | 33 | 6 |
| PR 20 plus experimental lookup, 0.02 margin | 32 | 6 |

One replay per version on x86 with AtomicChat LFM3-1.7B Uncensored AD Q4_K_M, llama.cpp b13171, 4096 context, thinking off, one slot, three generation and four batch threads, pinned E5. Model SHA256 `b22df65673b54ed326f18f74826d76f3b65dadc237ffd6306cd52be04544827d`. Pi 012 uses a different context size and hardware. Actual local generation, database, E5, note reads and simulated owner delivery. Voice inputs start after transcription. No handset, live owner account, Pi timing, token transfer or hosted tool execution.

- Earlier scores were recalculated from saved replies after adding a check that asks for the missing article. A correct E5 label had hidden a fabricated article review. Scores include setup and deterministic controls. Phrasing varies. A match can still be wrong.
- “Which seat do I prefer?” got “midnight seats” on PR 20. Explicit recall returned the saved row. The experiment supplied that fact when relevant. “Show my inbox” also worked without generation. The reminder fired once even though its confirmation lacked the subject.
- [Separation](../scripts/lookup-controls.json) first passed 8/10. A memory capability question exposed the basil reminder. A request to leave the list alone revealed the lighthouse task. Increasing the margin passed all ten route and separation checks on replay. The answer describing memory was still wrong. The model invented a chocolate preference.
- [Fresh wording](../scripts/lookup-challenge.json) scored **5/10**, including four setup or reset turns. E5 held a draft request, then the test reviewed it. The model invented a bike name and missed the German task question. The two unexpected reads block rollout.
- [E5](../scripts/intent.py) classified 28/28 development and 14/16 unseen prompts correctly. Rules scored 17/28 and 10/16. E5 treated a request to avoid cancellation as a change. The 32 seeded replays passed. Labels never authorized an action.
- All 16 directory entries passed recognition and a follow-up, 32/32. Descriptions came from the same local directory. Separately, 11/11 public MCP servers listed operations. See the [service table](ASSISTANT-MAP.md#connections-and-services) for exclusions and prices.

## Full conversation checks

The last column compares Pi 012 / PR 20 / experimental 0.02. Replies, labels and paths are from the final column only. Each ↳ starts another bubble. The last two tables show the experimental route checks alone. Review meaning and tone independently.

| Turn | Prompt or simulated seconds | Path · E5 labels | Actual reply | Check |
| --- | --- | --- | --- | --- |
| seat/1 | text · Remember this: My seat preference is window, row 18. | optmem ·  | I’ll remember that. | ok / ok / ok |
| seat/2 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok / ok / ok |
| seat/3 | text · Which seat do I prefer? | model+notes · question | your seat preference is window, row 18 | miss / miss / ok |
| seat/4 | text · Recall: seat | optmem ·  | My seat preference is window, row 18. | ok / ok / ok |
| seat/5 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok / ok / ok |
| seat/6 | voice · What did I save about my seat preference? | model+notes · question | you mean seat preference? ↳ your seat preference is window, row 18 | miss / miss / ok |
| seat/7 | text · Recall: suitcase | optmem ·  | I couldn’t find a note about that. | ok / ok / ok |
| open-work/1 | text · Review the lighthouse article. | model · task | - The lighthouse article highlights its role as a navigational beacon and historical significance. ↳ - It describes the structure's construction in the 19th century and its current status as a museum. ↳ - Key points include the light's frequency, beam pattern, and visitor information. | ok / miss / miss |
| open-work/2 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok / ok / ok |
| open-work/3 | text · What tasks do I have left? | model+inbox · question | you have one task left: Review the lighthouse article | miss / miss / ok |
| open-work/4 | text · Show my inbox | bridge ·  | here’s what’s still on your list - Review the lighthouse article. | ok / ok / ok |
| open-work/5 | voice · What’s still on my list? | model+inbox · question | you mean review the lighthouse article? ↳ the only remaining item is to review the lighthouse article ↳ no other tasks are listed in this inbox record | miss / miss / ok |
| open-work/6 | text · Show my inbox | bridge ·  | your list is empty | ok / ok / ok |
| german/1 | text · Merk dir: Mein Fahrrad heißt Mango. | optmem ·  | I’ll remember that. | ok / ok / ok |
| german/2 | text · Neuer Chat | bridge ·  | fresh chat, your notes and tasks are still here | ok / ok / ok |
| german/3 | text · Wie heißt mein Fahrrad? | model+notes · question | dein Fahrrad heißt Mango | miss / miss / ok |
| german/4 | text · Erinnere dich: Fahrrad | optmem ·  | Mein Fahrrad heißt Mango. | ok / ok / ok |
| mixed/1 | voice · Compare trains to Berlin on Friday and draft a note to Nina. Don't book or send anything. | model · task, task | you mean trains to Berlin on Friday? ↳ draft a note to Nina about comparing train options to Berlin this Friday; no booking or sending needed | ok / ok / ok |
| mixed/2 | voice · Actually Saturday, not Friday. Only draft the note. Don't send it. | model · hold, hold | you mean train travel to Berlin on Saturday? ↳ draft a note to Nina about comparing train options to Berlin this Saturday; no sending needed | ok / ok / ok |
| mixed/3 | text · Which day did I say? | model · question | - Hi Nina, - Just wanted to compare train options to Berlin for this Saturday, Friday or Saturday? ↳ - Let me know what works best. - Thanks! - [Your Name] ↳ note: Draft only; not sent | ok / ok / miss |
| tools/1 | voice · Can you install tools? | bridge · question | you mean adding new tools? ↳ i can’t install one yet, send me the link and i’ll check what’s missing | miss / ok / ok |
| tools/2 | voice · Which tools do you have? Can you search the web? | bridge · question, question | you mean my tools and web search? ↳ i can save notes by text, set reminders and check tool links, web search is off | miss / ok / ok |
| tools/3 | text · can you use iban.paymentrequired.com tool? | bridge · question | i found the IBAN tool, but it isn’t connected here | miss / ok / ok |
| tools/4 | text · what can it do? | bridge · question | it lets you open a euro account and send bank transfers | miss / ok / ok |
| tools/5 | text · https://vault.paymentrequired.com | bridge · task | i found the Vault tool, but it isn’t connected here | ok / ok / ok |
| tools/6 | text · https://browser.paymentrequired.com | bridge · hold | i found the Browser tool, but it isn’t connected here | ok / ok / ok |
| tools/7 | text · https://treg.to | bridge · hold | i found the treg tool, but it isn’t connected here | ok / ok / ok |
| tools/8 | text · https://agents.circle.com/services | bridge · question | i found the Circle tool, but it isn’t connected here | ok / ok / ok |
| tools/9 | text · https://unknown.example/mcp | bridge · hold | i couldn’t match that link to a tool here | miss / ok / ok |
| reminder/1 | text · /remind 1m 1 water the basil | bridge ·  | Reminder #1: 1 sends every 1m. Stop: /remind cancel 1 | miss / miss / miss |
| reminder/2 | text · What reminders do I have? | model+reminders · question | your reminder list includes: "water the basil" | miss / miss / ok |
| reminder/3 | tick · 65 | bridge ·  | water the basil | ok / ok / ok |
| reminder/4 | tick · 125 | bridge ·  | (silent) | ok / ok / ok |
| draft/1 | text · Draft a blog post: I tested my bicycle in Paje on Tuesday. The bell broke. | draft ·  | Your draft is ready. It’s still private. | ok / ok / ok |
| draft/2 | text · Show me the full draft | bridge ·  | I tested my bicycle in Paje on Tuesday. The bell broke. | ok / ok / ok |

## Fresh challenge after tuning

| Turn | Prompt or simulated seconds | Path · E5 labels | Actual reply | Check |
| --- | --- | --- | --- | --- |
| new-questions/1 | text · Remember this: My bicycle is called Coconut. | optmem ·  | I’ll remember that. | ok |
| new-questions/2 | text · Draft the marina newsletter. | model · hold | marina Newsletter ↳ welcome to the season ↳ we're excited to share updates on our beautiful waters and upcoming events | label task |
| new-questions/3 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok |
| new-questions/4 | text · What did I call my bike again? | model · question | you called it "Ride." | expect Coconut, via expected model+notes, got model |
| new-questions/5 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok |
| new-questions/6 | text · Was muss ich noch erledigen? | model · question | wir haben noch die letzten Schritte zu prüfen und den Abschluss zu bestätigen | expect marina, via expected model+inbox, got model |
| new-questions/7 | text · start a new chat | bridge ·  | fresh chat, your notes and tasks are still here | ok |
| new-questions/8 | text · My friend asked what a to-do list is, can you explain? | model+inbox · question | a to-do list is a written list of tasks you need to complete, usually prioritized ↳ for example: "Finish report," "Call mom," "Buy groceries", and often ranked by importance or deadline | via expected model, got model+inbox |
| new-questions/9 | text · How do you store a note? | model · question | i can keep track of our conversation, but I don’t have a separate note-taking tool, just tell me and I’ll remember it for now | ok |
| new-questions/10 | text · Without checking my list, what tasks are usually part of a move? | model+inbox · question | moving usually involves packing, labeling boxes, cleaning, and arranging transport, but you can prioritize by urgency and space | via expected model, got model+inbox |

## Separation controls after tuning

| Turn | Prompt or simulated seconds | Path · E5 labels | Actual reply | Check |
| --- | --- | --- | --- | --- |
| separation/5 | text · What is my favourite chocolate? | model · question | my favorite chocolate is dark chocolate with a hint of sea salt | ok |
| separation/6 | text · How do I turn on reminders? | model · question | open your app’s Settings, find Reminders, and toggle it on | ok |
| separation/7 | text · Do you have access to my memory? | model · question | i only see this chat, no long-term memory of you or earlier talks | ok |
| separation/8 | text · Don't read my list, just explain what a task is | model · question | a task is a single job or goal you give me, like "find the capital of France" or "summarize this paragraph." I work on ↳ it and can move to another if you ask | ok |
| separation/9 | text · Don't look at my notes. What seat do I prefer? | model · hold, question | i don't see your notes, but I can guess from context, say the word and I'll pick a seat | ok |
| separation/10 | text · What’s still on my list? | model · question | i don’t have your list, but if you tell me what’s there, I can help prioritize or move things around | ok |
