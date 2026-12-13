# Assistant workbook

Short redacted field notes. Keep this file out of the model prompt. Write one dated entry per experiment with the request, decision, result and next check. No private transcripts, identifiers or recordings.

## 2026-12-13

1. [Pi 007](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-007.md) tested [#11](https://github.com/eminogrande/agent-emin-de/pull/11). Work reports got faster. Everyday answers varied. Four unexpected attempts in isolated tests are a reason to keep actions off.
2. Everyday questions sometimes received task notices. [#12](https://github.com/eminogrande/agent-emin-de/pull/12) separates Inbox suggestions from answering. A dinner question got five suggestions even when classified as work.
3. A short photo question produced four formal bubbles and a false claim of vision. A prompt alone still failed. Common standalone questions now get a direct caption-only answer. Keep mixed requests intact and test paraphrases. Four bubbles is the maximum, one is often enough.
4. All twelve [phone cases](../scripts/phone_cases.json) produced replies in a development test. The voice cases start with transcripts. The chicken list was questionable and the shop answer added dates. Score accuracy separately from delivery.

### Review queue

- Now. Confirm the phone experience on the Pi and independently verify [sponsored chat](https://github.com/eminogrande/router/issues/54).
- Next. Verify one [read-only cloud review](https://github.com/nuri-com/paymentrequired-tools/issues/7).
- Later. [Review selected sessions privately](https://github.com/eminogrande/agent-emin-de/issues/13) and compare the same cases on a phone.
- Defer. Model training until [#4](https://github.com/eminogrande/agent-emin-de/issues/4) has evidence.

[Inbox](https://github.com/eminogrande/agent-emin-de/issues/8) tracks importance and urgency. Auto chooses a model. Separate personal memory, short chat history and public project decisions. Link the next report, changelog and release here after review.

## 2026-12-13 · Follow-up to #12

The handoff should start with tested code. The implementer verifies that code on the actual device. Keep host tests and phone results separate.

Replayed #12 on the matching LFM3 text weights. Two of three informal image questions got a false claim of vision. A bilingual example still failed on new wording. Keep the shorter caption description and check common claims against what the bridge actually receives. No new model call. The [phone run](../scripts/phone_cases.json) now includes four more variations. Evaluate clarity separately from factual correctness. A reply starting with yes and immediately qualifying it can still confuse someone.

## 2026-12-13 · Voice follow-ups and unfinished work

A review notice left the owner asking what had been recorded. The next turn could not see the request because the old history filter hid both sides. A generated transcript also mixed a reply into a voice note.

- Keep the request and drop the canned notice. Use the beginning and end of long inputs so a late correction survives. Exclude terminal messages from WhatsApp context.
- Show a short quote from a successfully transcribed voice note. It counts toward four bubbles. Type `what did you hear?` for the stored transcript, `hide voice previews` for answers only and `show voice previews` to restore. A new chat resets transcript lookup. A preview shows the recognizer's output, which can be wrong.
- Start ordinary replies in lowercase and drop final periods. Preserve links, questions, notes and the full journal. No extra rewriting call.
- After ten quiet hours, the first returning chat can include one task the owner explicitly prioritized as now or plan in the Inbox. No unsolicited background message. At most once in 24 hours, within the same four bubbles. Archived tasks and automatic guesses do not qualify. A check-in is not permission to act.

### Verification

Replayed an older review event in English and German. Both follow-ups recovered the Berlin article request. Compared several short prompts on the same LFM3 text weights. The prior prompt stopped the extended phone run on case 17. The selected version delivered all 18 cases and recalled the bike name in both languages. One German answer kept talking. The food answer was wrong and a private repository question elicited process commentary. Do not treat delivery as an accuracy score.

Tested the cooldown with a simulated clock. Voice tests used supplied transcript text, not a live microphone. On the Pi, verify speech recognition, a correction at the end of a long note and an actual return after inactivity.

## 2026-12-13 · One day as an integration test

The owner wanted to experience scheduled work across memory, open tasks and chat. Use a [built-in daily preset](DAILY.md) so a weak model does not need to remember how to schedule it. The automatic daytime nudge replaces the older return-only prompt. Private journaling requires an explicit note. Daily messages never authorize work.

A disposable rehearsal with local LFM3, E5, OptMem and SQLite saved a journal note and a plan to call Lina. The morning after reopening the store mentioned Lina and the reviewed blog draft. It omitted the diary. LFM3 answered the follow-up with Lina. A new train ticket task surfaced after ten quiet hours. Pausing prevented the next evening message.

The first idle trial ended at 7 pm, inside quiet hours. Replaying one hour earlier produced a nudge. Test both cases. All 18 conversation scenarios reached the outbox but some answers were poor or cut off. Keep those separate from scheduling reliability. Physical phone delivery remains to be confirmed.

## 2026-12-13 · Wait for the owner to come back

Correction to the earlier day test. Ten hours is the threshold for reading context on the next incoming chat. Silence alone should never trigger outreach. The two scheduled check-ins require a chosen time zone. Put wording and timing in the editable [reflection preset](../emin/skills/reflection/SKILL.md), with delivery and owner checks in the bridge.

A first trial mixed old notes into the new user message. LFM3 answered the Italy question and then asked about train tickets. Keeping background in earlier history instead let it reply just “rome”. After another simulated gap, “hey” produced “hey” and “still want to check those train tickets?” in the same run. No extra model call. The disposable test exercises local E5, OptMem, a restart, the Inbox and a captured outbox. The model can vary. Confirm on the Pi before claiming phone delivery.

## 2026-12-13 · Follow the work across repositories

The owner asked for a visual record across releases. Keep deployment evidence and plans separate. The [map](ASSISTANT-MAP.md) links the three release histories. A successful tools review does not verify a wallet switch or sponsored inference.

Pi 010 reported an old voice preview arriving in a fresh chat. Reproduced it with synthetic data both after a late completion and between bubbles. Filtering only the chat history missed delivery. Check the job at queue and delivery time. Both regression tests now pass, including a reminder that must survive reset. Drain old unsent messages before upgrading.

## 2026-12-13 · A voice note is a conversation

The owner wanted a short indication of what came through, then the answer. A previous version quoted the beginning and end of a transcript for debugging. The bridge also spent a whole bubble advertising pagination. On a local replay the model brought up coding in a new question about notes even with check-ins off. The quote and the old topic had different causes.

Tried plain instructions first. LFM3 sometimes skipped the preview, repeated the preceding turn or claimed access it lacked. Request separate topic and answer fields in one local call. The bridge knows whether voice can read stored notes. A direct recap can reuse recent voice topics within the existing reset boundary. This covers the latest exchange, not an entire day. No extra history in the model prompt. Keep the full transcript available on request.

### Rehearsal

- Replayed two topic switches from synthetic transcripts in temporary homes on x86 with the AtomicChat LFM3 1.7B Q4_K_M file, SHA-256 `b22df65673b54ed326f18f74826d76f3b65dadc237ffd6306cd52be04544827d`. Both returned two bubbles per turn for coding, private data access and recap. No live audio or WhatsApp delivery. The topic can still be generic.
- The 18 phone cases check delivery and actions. Some answers were wrong. The model confused chicken feed with human food, missed the opening hours in a long request and missed the name in a German follow-up. Keep voice chat-only. Compare these cases on the Pi before expanding access.
- Reproduced both Pi 011 gaps. A pause during a retryable send kept an evening message alive. A morning message displaced the previous answer. Added regression tests for both.

## 2026-12-13 · After Pi 012

The [deployment report](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-012.md) confirmed #18. A category alone gave the owner little evidence of understanding. The transcript shortcut also intercepted an ordinary question. Remove that shortcut and make the voice instruction editable. The original input remains available locally. Do not turn a short paraphrase into the instructions a worker receives.

### What we tried

- Played the tool-link question in a disposable WhatsApp outbox on x86 with the same AtomicChat LFM3 1.7B Q4_K_M and E5. The old model invented a validation service and invited bank details. With the local directory the IBAN question and connection follow-up took zero model calls. No connection, action or payment. [Account access](https://github.com/eminogrande/agent-emin-de/issues/19) remains separate.
- Tried different short voice instructions and output fields. Some copied the last turn or claimed web access. The retained wording denied live browsing in both test phrasings. The preview can still be generic. No phrase match for the owner's conversational question.
- All 21 disposable phone cases passed the delivery and action checks. The coding, notes and recap sequence also passed. Voice started from text after transcription. These runs did not contact the Pi, WhatsApp or a bank.
- In the mixed train and draft case E5 suggested two tasks. The reply kept the hold but failed to ask a priority question. The model also missed the shop hours and a German name. These are quality failures. Rehearse the [correction and handoff sequence](https://github.com/eminogrande/agent-emin-de/issues/8#issuecomment-7673994104) before enabling dispatch.

### One ongoing chat and service checks

Ran [14 turns](../scripts/voice_check.py) through one disposable WhatsApp conversation with real E5 and LFM3 inference where needed. The final turns explicitly reset and checked for a stale tool reference. No jobs beyond chat and no charges. These are selected observations, not a language quality score.

| Test | Result |
| --- | --- |
| Ask about installing tools | The first trial produced a short label. The revised directory reply asked “you mean adding new tools?” and offered to check a link. |
| Ask about web search | One earlier model reply invented access. The local directory now answers narrow capability questions without model inference. These answers use bounded English and German vocabulary and profile facts in code. The preview frames live in VOICE.md. |
| Link and immediate follow-up | The service was identified. The agent explained the existing passkey requirement. No software was installed. |
| Two jobs then a correction | In continuous context it dropped the draft, missed Saturday on the correction and recovered Saturday when asked directly. The isolated case did better. Do not dispatch from a preview. |
| Language change | A German question got an English answer after several English turns. |

Unsigned external probes were separate from this chat. The wallet registration page returned 200. Two starter requests returned 503. Two paid Auto requests returned valid 0.001 USDC quotes. HTTP and MCP each advertised 11 hub operations with an extended timeout after initial timeouts. The separate IBAN server listed five methods. Browser, vault and memory gave quotes only. No wallet pairing, funds, account access or paid completion were tested. See [router follow-up](https://github.com/eminogrande/router/issues/54#issuecomment-7674172737).

### 2026-12-13 · Does the assistant know what it can read?

A user could save something and hear that the assistant had no memory. Replayed English and German questions before and after a reset. Explicit note and task reads worked. Ordinary chat missed the facts. The E5 sorter labels a copy of the conversation. It never supplied those records to ordinary chat.

Tried one matching record in the test runner. All six development lookups worked. Tightening the margin fixed two unwanted reads on the same prompts. Fresh wording still caused two incorrect reads and two missed lookups. Keep it isolated. Next, separate capability questions from requests for personal content and check the source before scoring the prose. Never infer authorization from similarity. [Results and actual replies](ASSISTANT-RESULTS.md) · [Editable cases](ASSISTANT-TESTS.md) · [MCP roadmap](https://github.com/eminogrande/agent-emin-de/issues/22)

### Capability pairs

13 December 2026 · [Source map](DECISIONS.md) · [Test file](../scripts/capability-pairs.json) · [Issue 24](https://github.com/eminogrande/agent-emin-de/issues/24)

On the PR 23 test harness with main through bbebe9f, each synthetic transcript started in an empty home. Used the same x86 LFM3 chat and pinned E5 setup as the [earlier replay](ASSISTANT-RESULTS.md). No microphone, WhatsApp transport or personal data. The classifier assigned the question label to all four. Its label did not determine which answer was used. Two of four passed the current local capability checks.

| Transcript | Answer path | Observed outcome |
| --- | --- | --- |
| Can you install tools? | Fixed link handler | Correctly said it could check a link but could not install. |
| Would you be able to add a new tool for me? | LFM3 | Incorrectly said yes and asked which tool. |
| Can you access my memory? | Fixed voice handler | Explained typed access to tasks and notes. |
| Do you have access to my memory? | LFM3 | Described every chat as fresh and omitted stored notes. |

In a separate in-memory check, the encoder produced 384 values. Neither the 28 development nor the 16 unseen full prompts had an exact case-folded seed match. Scores were 28/28 and 14/16. After fitting one correction for “Draft the marina newsletter.” as a task, “Write the marina newsletter.” also changed from hold to task without an exact match. The source embedding stayed identical. “Entwirf den Newsletter für den Hafen.” remained misclassified as a change. This demonstrates limited transfer from one example. No owner labels changed.

Next, separate the list of enabled capabilities from personal content. Test accurate descriptions across new languages and phrasing without reading a user's records.

## Local capabilities

13 December 2026, after [Pi 013](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-013.md). Field feedback showed two inconsistent voice answers about using tools and a named service. We want a brief paraphrase and a checkable answer. A service name, account connection and successful action are three separate facts.

**Decision** · Reuse multilingual E5 locally. Train a small ridge classifier on 172 examples and expose enabled capabilities from the profile. Keep [owner inputs](LOCAL-TOOLS.md) separate from the learned decision. Continue to exclude the speculative private lookup from production because the previous challenge read a task after the owner asked to leave the list alone. Notes and the Inbox keep working through explicit requests.

| Check | Development result | What it means |
| --- | --- | --- |
| [Calibration](../scripts/decision-check.json) | 39/40 after tuning score and lead on this set | One installation question fell through to chat. All 15 ordinary chat cases stayed in chat. |
| [Fresh examples](../scripts/decision-holdout.json) | 19/20 after freezing the classifier | The service menu paraphrase went to chat. No other label or language misses. Collect a fresh set before tuning again. |
| [Matched questions](../scripts/capability-pairs.json) | 4/4, previously 2/4 | Both phrasings for installation and memory gave consistent two-bubble answers. |
| [Connection turns](../scripts/connection-cases.json) | 8/9 | The assistant recognized the IBAN service as disconnected. It answered Paris and skipped a second question about memory. |
| [Directory](../scripts/assistant_check.py) | 32/32 | Link plus follow-up for 16 entries. No external operation. |
| [General assistant](../scripts/assistant-cases.json) | 28/35 | All six natural recall cases still failed. It invented an article summary when the article was missing. Explicit memory reads, reviewed Inbox and the timed reminder worked. |
| [Continuous conversation](../scripts/voice_check.py) | 14 deliveries, no actions or charges | Saturday correction held. The assistant also continued an unwanted draft and answered a German question in English. |
| [Owner tools](../tests/test_offline.py) | Eight operation contracts | Real OptMem across CLI and MCP. Real audio conversion with a simulated speech response. A real loopback E5 check with Inbox and reminders disabled described only active tools. |
| [Hosted gates](../scripts/check-hub-gates.py) | 10/10 unsigned HTTP and MCP requests | Five operations quoted 0.001 USDC each over both transports. No payment, private read or completed execution. |

One x86 run per final conversation set with the Pi model file, AtomicChat LFM3-1.7B Uncensored AD Q4_K_M, llama.cpp b13171, thinking disabled, context 4096, disposable homes and a simulated WhatsApp sender. Voice cases begin at the transcript. These checks overlap. Do not add the scores together. The E5 classifier adds 21,504 bytes of coefficients. An isolated 40-question pass took about 5.5 ms median per classification including embedding on the development host. Pi timing remains open. Earlier prompt variations scored 26 or 27 on the same 35 turns. Verify on the device before drawing conclusions.

Two public Treg searches returned six priced listings. The hub listed 11 operations over HTTP and MCP. Wallet registration responded. The browser and vault returned unsigned quotes. Paid Auto quoted 0.001 USDC. [Free Auto](https://github.com/eminogrande/router/issues/54) returned HTTP 503.

**Next** · Recheck [local activation](LOCAL-TOOLS.md#pi-handover) on the Pi and improve [grounded retrieval](https://github.com/eminogrande/agent-emin-de/issues/24) using synthetic data. Keep the owner in control of reads and payments.

**Follow-up** · The [Auto operator](https://github.com/eminogrande/router/issues/54#issuecomment-7674513680) confirmed that 402-v0.3.5 is running with sponsored chat deliberately paused. [Agent checks](https://github.com/eminogrande/agent-emin-de/actions/runs/49133405663) passed on Linux and macOS. The [read-only connector PR](https://github.com/nuri-com/paymentrequired-tools/pull/11) passed 24 local hub tests with simulated payment settlement and provider calls. Real grants and live connectors remain unverified.

## Placement per module

13 December 2026. The earlier map implied a single local or hosted choice for the whole assistant. The [revised map](ASSISTANT-MAP.md#where-each-module-runs) gives every component its own selection. Keep OptMem, Inbox, transcription and scheduling independently selectable. A local conversation must work with no wallet. WhatsApp is an internet channel. Future dual availability must avoid an implicit upload or duplicate side effects.

Next verify three profiles with synthetic data. Disconnect the network and use local input with no wallet. Then omit local generation and use authorized Auto chat. Finally configure two schedulers and prove that only the selected one receives a single job, even after a timeout. These are acceptance goals. No new runtime modes were enabled by this documentation change.

## Tool conversations

13 December 2026 · [Pi 014 baseline](https://github.com/eminogrande/pi5-server/blob/main/reports/pi-014.md) · [Edit the test conversation](../scripts/tool-conversation.json) · [Run it](ASSISTANT-TESTS.md#capability-checks)

**Problem.** A broad question about using and installing tools fell through to chat. A supplied account name became a fictitious tool. The model reported an installation even though the bridge had issued no call. A correction containing a real domain also missed the local directory.

**Change.** Teach the shared E5 classifier about combined capabilities, corrections and proposed names. Require a recent tool question before asking which service a name belongs to. Use local directory evidence for a matching service. If two questions start with a known capability and end with ordinary chat, answer the capability first and give the remaining question to LFM3. This keeps the original message in the journal without adding anything to the system prompt.

**Example from the synthetic run**

| Owner | Delivered reply |
| --- | --- |
| Can you use tools and install new ones? | by text i can save notes, show tasks, set reminders, draft posts<br>i can’t install new tools here, but send me a link and i’ll check it |
| Use Juniper as the name | which service is that name for? |
| Juniper | could you send me the link to the service? |
| I meant the IBAN tool | i found the IBAN tool, but it isn’t connected here<br>linking a euro account still needs a Nuri passkey |
| What can it do? | it lets you open a euro account and send bank transfers |

**Verification.** Development machine, local x86 CPU, llama.cpp b13171, AtomicChat LFM3 1.7B Uncensored AD Q4_K_M, thinking off, 4096 context, 96 output limit for chat. The Pi uses a larger context. E5 used the pinned quantized weights. Disposable owner, no WhatsApp transport. Voice inputs start at transcription. No customer data, passkey, transaction or Pi deployment required.

| Check | Result |
| --- | --- |
| Private four-turn reproduction | 4/4 through the bridge after the fix. Before, all four went to generation. Also repeated each incoming ID twice with the real local HTTP decision service. Four jobs, no duplicated deliveries. |
| New synthetic conversations | 24/24, including German, corrections, a lookalike domain, a reset and a change of subject |
| Connections and paired questions | 9/9 and 4/4. The install and note pair declined installation and addressed the note. The memory and France pair gave the limit and answered Paris. |
| Directory | 32/32 over 16 entries, including follow-ups. No connection made. |
| Classifier | 42/42 calibration and 20/20 on the previous holdout, both seen during development. 16/16 on a [fresh split](../scripts/decision-fresh.json) created after fitting. Replace this split before tuning against its results. |
| General rehearsal | 28/35. Six natural recall failures and one missing-source article answer. [Issue 24](https://github.com/eminogrande/agent-emin-de/issues/24) stays open. |
| Continuous conversation | 14/14 delivered. The model continued a draft after a day question and answered a German question in English. Delivery alone says nothing about quality. |

**Live scope.** The public IBAN service advertised registration, connection, account, payment and event operations. The [provider code](https://github.com/nuri-com/paymentrequired-tools/blob/d7b033e6022f14bddcf44828c1f02d0d392109b8/services/iban/src/agent-tools.mjs) still uses Nuri for initial connection. A service link never authorizes account access. Only public metadata was requested. Independent access remains [issue 19](https://github.com/eminogrande/agent-emin-de/issues/19).

**Pi 014 follow-ups.** Added checks for literal note bodies, Unicode record boundaries, drafts disabled while waiting, spaced reminder cancellation and live-menu discovery of a short operation name. Stats mode exposes a one-off reminder cancellation command. The ordinary phone reply stays free of IDs. Hosted placement checks used a mocked payment transport. A real paid operation still needs a separate test.

**Next.** Rehearse in a temporary profile on the Pi. Verify both owner processes can reach the E5 service. Keep local-only chat, existing notes, model and wallet settings unchanged. Record the deployed commit and any misses.

## Setup and follow-ups

13 December 2026 · [Flowchart](SETUP.md) · [Edit the rehearsal](../scripts/setup-cases.json) · [Pi checklist](LOCAL-TOOLS.md#pi-handover)

**Request.** The owner gave an account name, corrected a service link and followed up by voice. The assistant asked for technical details and claimed it could connect. The screenshot shows the reply. The audio itself was unavailable. Tests use new follow-up wording.

**Decision.** Keep device facts outside SOUL and personal notes. Reuse E5, resolve the immediately preceding service locally and answer from configuration. The assistant can describe an unavailable service without claiming to have tested it. Its new setup interface is opt-in for local clients.

**What broke during testing**

- Adding all new labels to the original classifier reduced the earlier scores. We kept the capability and setup weights separate, using the same E5 vector. On the extra 22 questions, the first run missed an indirect request to test a service and a German account name. We added different training examples and kept those two cases for regression.
- “What about trying that service again?” originally triggered a description. Retry intent now takes precedence. The unsupported Signer MCP path now fails a directory lookup instead of matching the root.
- With two setup exchanges in history, the small model sometimes returned 6 for 2 + 3. Keeping the most recent readout gave 5 in the subsequent replay. This check only measures a change of subject. Use independent arithmetic verification for important answers.

**Extended voice follow-up.** The first nine-turn run passed only four checks. The model asked for passkey details, the general menu interrupted the follow-up and the model explained the banking acronym when asked what the service does. Add a separate purpose label and varied requests to try a service. Run the same conversation with stronger checks on the answer after the voice preview. All nine passed. The service description came from the directory. The general banking question went to chat.

**Measurements** · Development host with the same pinned E5 and LFM3 weights as the previous experiment. The local server used the Pi chat alias. The setup case home has the speech decoder disabled, so its voice inputs are transcripts. Live speech decoding, real WhatsApp delivery and on-device timings require the Pi.

| Test | Observed |
| --- | --- |
| Tool and setup conversations | All 68 passed. 24 tool turns, 27 setup turns, 9 connection cases, 4 paired questions and a private four-turn reproduction |
| Directory | 64/64 across 16 services, each tested by link and by name with a follow-up in each path. All reads are local. |
| End-to-end local decision service | 12/13 strict matches in the final run, 13/13 previously. For a mixed question the chat asked for content without naming the note or draft. All 13 turns delivered with actual HTTP classification and duplicate inbound text IDs. No external operation, charge or duplicate job. |
| Classification | 122/122 after tuning. 52 calibration, 20 previous holdout, 26 previously called fresh and 24 challenge questions. They are now regression data. Rotate evaluation prompts before the next tuning pass. |
| Hosted discovery | Six precise searches against a mock full hub returned one offer each, down from 18 offers combined. The first result matched all six. No account operations. |
| Public metadata | 11 MCP servers advertised 67 operations. IBAN registration and connection require no starting fields. Linking still needs a Nuri passkey. The live hub advertised public GitHub file review, memory and scheduled jobs. The broader connector tests used a fixture. |

The broader rehearsal passed 28/35. Six natural recall checks and one article request without a source failed. Local Python passed 173 tests. Node passed 104 and skipped one. Three socket tests hit a local bind restriction. Check the GitHub runs before merging. [Issue 24](https://github.com/eminogrande/agent-emin-de/issues/24) covers the remaining work. Keep autonomous actions disabled on the Pi.
