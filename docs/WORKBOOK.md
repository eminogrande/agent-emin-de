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
