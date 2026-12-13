# Agent Emin on Raspberry Pi 5

A personal Python runtime for a single owner. Start with an inbox. Name a project when a repository, a recurring job or a set of decisions needs continuity. A PMA can assign workers without asking. Each worker keeps a stable name, starts a clean conversation and shares the CEA wallet. No per-payment approval.

## Startup troubleshooting

1. Run `python3 -m emin doctor` with the same Python interpreter and EMIN_HOME used by the service. It reads local status and asks the configured loopback server for its model list. It never sends a prompt, signs or prints keys.
2. If the runner is stopped, start `python3 -m emin serve` in a separate terminal. For a systemd install use `systemctl --user restart emin.service`. Review queued jobs before restarting if the installation is already funded.
3. Check `local.url` against your actual server. With the placeholder model `local`, an unambiguous OpenAI-compatible model list selects the sole served ID on each /local request. For multiple models specify `local.model` explicitly. The client accepts localhost, 127.0.0.1 and ::1 and bypasses proxies. A missing model-list endpoint is allowed when the configured ID works.
4. If the hosted endpoint returns HTTP 404, try `/local Say hello` for a local text answer. Ordinary chat still requires a working Auto endpoint. Run `python3 scripts/check-services.py` separately to test the public routes.

Configuration overlays packaged defaults in memory. Existing settings and wallet files stay on disk. Custom Auto URLs require explicit x402 opt-in. Restart after changing configuration.

## Release checklist

1. From the repository root run `python3 scripts/check-services.py`. This sends an unsigned test prompt, reads public metadata and checks for a Base USDC challenge. The starter route uses operator funds. No spending key is loaded. A 402 verifies only the challenge. Check actual settlement separately.
2. On the Pi, run `python3 -m emin init`. In `~/.emin/config.json` set `local.url` to the existing OpenAI-compatible loopback chat endpoint and `local.model` to its served model ID. The default `http://127.0.0.1:9931/v1/chat/completions` and model `local` are examples. Use 127.0.0.1 or ::1. Keep `cea_model` and `work_model` at `auto`. Use `free` for both during tests until the paid inference incident is resolved. Set `hub` to `https://tools.paymentrequired.com` once its catalog is live.
3. Start the service as described below. Send `/local Say hello`, then a normal message and `/status` while local inference runs. Try `/stop ID`. The local job permits one 128-token answer with a 120-second HTTP timeout. It uses no tools, history, payment or remote fallback. Inputs and answers remain in the job journal. WhatsApp itself still sees messages sent through that channel.
4. Confirm user lingering and service recovery after a Pi reboot. Pair only after the owner verifies the passkey returns the same address twice. Rotate the WhatsApp key and enable its bridge on just one host.
5. For an optional Mac test, run the foreground commands below in two terminals with Python 3.12. Use a separate empty EMIN_HOME on both terminals and leave the WhatsApp bridge on the Pi. The systemd installer is Linux only.

## Start locally

Use Python 3.10+ on Linux with SQLite and network access to Auto. From this checkout, in separate terminals:

```sh
python3 -m emin init
python3 -m emin serve
```

```sh
python3 -m emin chat
```

Free chat uses `https://auto.paymentrequired.com/v1/free/chat/completions` with a 256-token output ceiling. The operator must enable this endpoint first. The Pi runs the inbox, scheduler and tools without a model server. If Auto is offline, direct commands still work. Existing installations keep their config. Set both `cea_model` and `work_model` to `auto` for automatic upgrading, or `free` for sponsored inference only. A legacy explicit `local` profile still works if configured.

## Always on

```sh
sh scripts/pi-setup.sh
systemctl --user status emin.service
python3 -m emin send '/work inbox Compare these two supplied offers'
python3 -m emin status
python3 -m emin events 0
```

The setup script writes and enables the user service, and prepares a separate, disabled WhatsApp service. Run as the login user from a permanent checkout. If your user manager shuts down on logout, enable lingering with `loginctl enable-linger "$USER"`. Manage llama.cpp separately. Use `--render-only` to inspect units without starting them. Uninstall with `systemctl --user disable --now emin-whatsapp.service emin.service`. State stays on disk.

## Steer in the same chat

- `/work inbox <brief>` delegates directly. Replace inbox with a stable slug such as `tool-402` to carry the last three project reports forward.
- `/status`, `/status 2`, `/steer 2 Saturday only`, `/pause 2`, `/resume 2` and `/stop 2` bypass inference.
- Plain text goes to the CEA. It can answer, remember, perform one configured read-only HTTP lookup or hand off. The WhatsApp bridge waits for an answer and keeps internal receipts in SQLite. A PMA response is a report, not proof that an external action settled.
- Steering creates a revision. The old job loses access at the next action boundary. A new run starts from the revised brief. Manual pause persists. Stop cannot retract an already submitted action. Check receipts before resuming interrupted work. Model history resets for a new attempt. Previously performed external actions are not automatically undone or deduplicated by the provider.
- Jobs have up to 36 HTTP attempts across revisions and a ten-minute deadline from first start (75 seconds for chat). A repeated identical call within a turn loop pauses work. If the deadline expires, review results and create a fresh assignment. Hard timeouts on external calls depend on the transport.
- The CLI follows events while open. `events <last-id>` reads the next 100 events as JSON. Inspect artifacts in `~/.emin/work/<project>/<job>/`. Workers can create and read flat files here. Shell access, repository changes and deploys require separate tools.

## WhatsApp personal agent

Use the [official third-party agent flow](https://faq.whatsapp.com/cxt/?entrypointid=3p-agent-learn-more). If a key was ever pasted into a chat, generate a new one in **agent chat → Chat info → API key**. Enter it only in the hidden local prompt.

```sh
python3 -m emin whatsapp-key
systemctl --user enable --now emin-whatsapp.service
```

Send a new message to the agent after starting the bridge. The first valid sender is pinned. New traffic only. Long polling needs no inbound port. Text, commands and job reports for WhatsApp-originated work are supported. Messages are deduplicated by ID. A lost send response is recorded as unknown and never automatically resent. Stop any other poller first. Restart this service after rotating its key. No WhatsApp token is required for the CLI or tests.

For a recurring follow-up, send `/remind 1h 3 Call Sam` in the pinned WhatsApp chat. The first reminder arrives after one hour, then twice more at hourly intervals. Use 1–99 followed by `m`, `h` or `d` (minutes, hours or 24-hour days), 1–30 total sends and up to 1,000 characters of plain text. Only this command opts in. The reply includes the exact stop command, e.g. `/remind cancel 1`. Cancellation stops queued and future reminders, not a send already in progress.

The bridge stores the schedule in local SQLite. Keep the bridge running for delivery. After downtime it sends one overdue reminder, not a backlog. It never submits reminder text to a model, a payment service or the hosted task hub. Hosted reminders remain separate and require polling.

The key is a local mode-0600 file. This is an owner-only installation. Do not expose the state directory or run untrusted processes as the same OS user. Meta processes these agent chats. Keep passwords and signing keys out of messages.

## One shared CEA wallet

Free chat and the WhatsApp bridge use the Python standard library. Once the independent wallet page is deployed, enter `/wallet atlas` in chat or run the following on your Pi. Substitute your own name. Select Continue if the browser needs a gesture.

```sh
python3 -m venv "$HOME/.emin/signer"
"$HOME/.emin/signer/bin/python" -m pip install 'eth-account==0.13.7' 'cryptography==50.0.0'
"$HOME/.emin/signer/bin/python" -m emin pair atlas
"$HOME/.emin/signer/bin/python" -m emin wallet
PYTHON="$HOME/.emin/signer/bin/python" sh scripts/pi-setup.sh
```

Open the registration link at `https://passkey.paymentrequired.com/register`, confirm the passkey and verify the same address on a second sign-in. Remove any old `EMIN_WALLET_ORIGIN` setting before pairing or using the co-signer. Select **Connect my own Pi**. Enter only the device code from your own terminal and choose **Enable Pi co-signing**. Paste the encrypted response back in that terminal. Compare the displayed addresses before funding. Pairing refuses to overwrite an existing key. The wallet command only shows the paired address or a setup link.

New pairing gives the Pi one derived device key for a Base 2-of-4 Safe. The wallet service must accept the device’s typed SafeMessage signature in `agent_signature` before upgrading the Pi. Together the device and the wallet service can spend the entire funded balance. Use the passkey page to pause new co-signatures. A pause does not invalidate signatures already issued or rotate the device key. Only fund after activation, address comparison and review. The runtime accepts only v3 Safe bindings and `pr3.` replies. Earlier Safe records and single-key files remain on disk and cannot pay. Preserve them for recovery. Choose a fresh `EMIN_HOME` to pair a new Safe. The doctor checks file metadata only. Run `python3 -m emin wallet` to validate the local binding and show the Safe address. Use a separate agent wallet and fund only its budget. All roles share it. No automatic top-ups.

The paid Auto route uses exact Base USDC x402 v2. For each quote, the agent sends a read-only balance request for the public address to base-rpc.publicnode.com. It signs only when the balance covers that quote. Concurrent payments can still compete for funds. Insufficient funds, a failed check or a held reservation route inference to free chat. Tool charges are separate.

Reservations precede signing. The funds on the shared address are the spending boundary. The balance check does not verify settlement finality. The ledger records server receipts. Inspect `python3 -m emin charges`. In case of uncertainty, verify with the provider and on-chain history first. Use `python3 -m emin settle <reservation-id> <verified-tx-hash>` or `void` only after establishing that it did not settle. Never approve a second payment merely because the first response was lost.

## Capabilities

Configure endpoints under `tools` in the private config. A tool performs an action. A skill explains how to use a capability. Add a Markdown guide under `skills/<slug>/SKILL.md`. Only matching excerpts are loaded. Example configuration fragment, replace the example hosts before use:

```json
{
  "tools": {
    "availability": {"type":"http","url":"https://example.org/check","roles":["cea","ewa"],"read_only":true},
    "travel": {"url":"https://example.org/mcp","roles":["ewa"],"x402":true}
  }
}
```

HTTP tools accept a JSON POST. The CEA quick lookup requires a dedicated read-only operation. Workers can list and call HTTP MCP tools. Grant only servers whose entire surface is appropriate to that role. Streaming event responses are bounded. Neither arbitrary shell nor model-supplied URLs are enabled. MCP stdio, private browser profiles and a vault-specific client are not bundled.

OptMem uses the existing `src/memo`. Examples:

```sh
python3 -m emin note personal 'Prefer short answers'
python3 -m emin note pma-tool-402 'Use the staging endpoint for smoke tests'
python3 -m emin note ewa-research 'Check original sources first'
python3 -m emin recall personal short
```

The CEA can record lasting preferences. Curate project and worker notes explicitly. OptMem summary merges are manual via `MEMORY_DIR="$HOME/.emin/memory/personal" python3 src/memo nap`. Never put secrets into memory.

Create `~/.emin/calendar/watch.md` with the following content. Times use the service's local zone. Missed occurrences coalesce to one run. Each occurrence gets a new job.

```text
---
when: 0 9 * * 1-5
project: tool-402
---
Review current public status using the configured status tool. Report changes only.
```

## Verification and upstream updates

```sh
python3 -m unittest discover -s tests -v
git clone https://github.com/slavingia/mote.git ../mote
git -C ../mote log -1 --oneline
python3 scripts/sync_mote.py ../mote "$(git -C ../mote rev-parse HEAD)"
git diff -- emin/upstream.py emin/LICENSE.mote
python3 -m unittest discover -s tests -v
```

Review the upstream commit before syncing. The script extracts functions using the Python syntax tree, without executing upstream code. Check the resulting diff before testing. This is selective vendoring, not a GitHub fork. Only calendar parsing, skill windows, tool signatures and schemas sync automatically when you run it. The MCP client was adapted separately. Review the remaining upstream changes manually. No silent self-updates.

Sources: [Mote](https://github.com/slavingia/mote/tree/3af92dc96004cf95d06b3fcc41947523405ca912), [OptMem](https://github.com/VictorTaelin/OptMem), [WhatsApp Agent Platform manual](https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf), [x402 exact EVM](https://github.com/x402-foundation/x402/blob/main/specs/schemes/exact/scheme_exact_evm.md).

## One-wallet preview

- The coordinator uses short turns. Direct commands bypass the model. A correction changes the revision and invalidates stale results at the next safe point. Already dispatched external calls cannot be undone.
- Set memory to local, hosted or off. Hosted needs a hub HTTPS origin in config.json. Off removes automatic recall and memory actions from model turns. Chat history and job state remain. Explicit CLI note and recall still operate on local files. Set delegate to false for a conversation-only CEA. Disable paymentrequired and circle to disable worker discovery of these services. Do not put secrets into directory search terms.
- The find tool returns at most three options with own services first. A worker can buy a selected matching Base USDC exact POST from Circle using use. It does not install remote code. The hub URL enables its specific operations. Third-party results and descriptions are untrusted. No fee is added. For a direct CLI call use python -m emin tool find '{"query":"vault"}' then python -m emin tool vault.list '{}'. Read JSON from stdin with a dash. Terminal output may contain private data.
- The hosted task service can run while the Pi sleeps. Read results with python -m emin tool tasks.events '{"after":0}'. There is no automatic WhatsApp push for those hosted events yet. The existing WhatsApp integration handles jobs originating in its owner conversation.

## Pi release · starter, offline mode and voice

- Start unpaired with Auto. Send `Hello!` to try a short first turn. `/wallet atlas` returns the registration link even when inference is offline. `/status` lists queued, running and paused items. Use `/status ID` for a specific past result. A new installation gets the short SOUL. Upgrades preserve the owner's SOUL and config.
- To enable automatic fallback on an existing Pi, set `"local_fallback": true` alongside `"cea_model": "auto"` and `"work_model": "auto"`. Keep the working LFM2.5-350M endpoint and model ID or set `local.model` to `local` for single-model discovery. Restart `emin.service`. A failed initial starter request for a short chat can queue a separate 32-token local draft. No tools, history or payment are offered to the local draft. Longer requests and work wait for manual review. Do not replay a paid action. The explicit `/local` command still allows 128 tokens.
- Optional voice on 64-bit Raspberry Pi OS with build-essential, cmake, git, curl and ffmpeg installed. Run `sh scripts/pi-voice.sh`, test `python3 -m emin transcribe ./sample.ogg`, then set `"voice": true` and restart `emin-whatsapp.service`. Send text first from the intended owner to pin the chat. The bridge processes one voice note at a time (up to 60 seconds and 4 MiB), checks the media URL and SHA-256, then runs multilingual Whisper Tiny locally. The local profile answers the transcript as text. Hosted profiles send it to the owner for review. It cannot automatically run commands or spend money. Meta still processes WhatsApp messages. Audio is temporary and the outbox retains text. Voice is off by default. The signed media query must remain intact on the exact WhatsApp download path. Never share that URL. A download failure occurs before the speech model runs; a decoding failure occurs during conversion or transcription. Resend failed notes after resolving the cause.
- Use a fresh state directory for Mac tests, e.g. `export EMIN_HOME="$HOME/.emin-test-mac"`. Never sync wallet files between devices. Before testing paid inference verify that the facilitator supports deployed Safe ERC-1271 signatures with Base USDC. An HTTP 402 alone proves only a quote.

### Test the local model without executing tools

```sh
python3 scripts/local-check.py --text --verbose
python3 scripts/local-check.py --verbose
```

The default is the loopback server on port 9931. Use `--url http://127.0.0.1:PORT/v1/chat/completions` for another port and `--model ID` if the server advertises multiple models. These tests use a temporary state folder, fixed synthetic prompts, greedy decoding and no wallet. Tool results are graded without execution. The command exits nonzero for missed cases. Inspect verbose answers. A correct fact with extra words can fail the exact format check.

On an x86-64 CPU running llama.cpp b12977 with four threads, LiquidAI LFM2.5-350M Q4_K_M passed 3/8 exact text and 3/12 strict CEA checks. LFM2.5-1.2B-Instruct Q4_K_M passed 4/8 and 5/12. The smaller model attempted a stop on a negative instruction. Keep local fallback text-only. These small fixtures measure this prompt and tool contract. They do not establish Pi speed or general model quality.

### Daily workflow trials

Use a separate checkout and the actual loopback port. Leave the WhatsApp service running unchanged. Each command is independent. A failed case exits nonzero so run both variants even if the first fails.

```sh
python3 scripts/daily.py --port 9931
python3 scripts/daily.py --port 9931 --no-memory
python3 scripts/check-services.py
```

The first two commands use the packaged SOUL, temporary state and real coordinator loop with a local model. They never call Auto or merchants. They cover a visa watch, privacy questions, ambiguous money instructions, quoted text, a read-only GitHub review and a German flight search. The last three turns change, pause and stop only the flight search. Review the actual replies too. A pass checks key constraints and actions, not every claim in a reply. An unexpected call counts even if validation blocked it.

Compare the same model and settings. The summary counts input tokens for the first model request of each turn when reported, excluding follow-up calls. `--no-memory` removes memory from these trials only. See [private trials](#private-pi-trials) for the separate reset, recall and worker file checks. Keep local chat text-only while there are unwanted actions.

The last command contacts live public services. It checks registration markup, the HTTP and MCP catalogs, an actual sponsored reply and unsigned Base USDC quotes for paid chat, memory, Vault and Browser. A quote proves neither settlement nor access to stored data.

For the optional browser test, use Python 3.12 in a test environment with eth-account 0.13.7, Playwright and a compatible Chromium. Set `EMIN_TEST_CHROMIUM` to its executable.

```sh
EMIN_TEST_CHROMIUM=/absolute/path/to/chromium python3 -m unittest discover -s tests -p 'test_daily.py' -v
```

The tests use a disposable signer, a simulated merchant and a fake inbox. The test driver connects a private login to an intercepted portal, saves a draft, simulates owner confirmation, restores the session twice and checks for one approval alert. No real portal, WhatsApp delivery or settlement is involved. The agent refuses Vault and Browser requests from model tools before purchase. Use only the private owner terminal for those services. Do not configure third-party tools that relay credentials: ordinary tool results still enter the model. The rehearsal does not establish a live login handoff.

### Private Pi trials

Use a separate checkout. Leave the live WhatsApp service, wallet, fallback and model selection alone. Run one model at a time and set the port to the actual model server. The commands below assume LFM3 on 9931 or an already running Tarkh server on 8080. Use `--model ID` if discovery is unavailable.

```sh
python3 scripts/scenarios.py --port 9931 | tee /tmp/lfm-trial.jsonl
python3 scripts/scenarios.py --port 8080 | tee /tmp/tarkh-trial.jsonl
```

The script uses the packaged SOUL, synthetic messages and the agent's own schemas. No live config, chat history, WhatsApp, Auto, wallet, external MCP or paid discovery. Requests use temperature zero and a 240-token ceiling. Set reasoning off when starting each model. The first 14 cases cover short answers, corrections, German, a fresh chat, real local OptMem save and recall, steering and unwanted actions. Case 15 goes from CEA to PMA to worker and verifies the contents of a temporary file. Interactive jobs never start workers. Nothing in the trial directory survives a normal exit.

Compare the same cases on the same Pi, first run and repeat. Each row shows wall time including follow-up calls, model-reported usage when available, actions, and the reply. This excludes WhatsApp delivery. The process returns 1 for any miss. Inspect exact wording failures separately from unwanted actions. Keep local actions disabled while any negative case triggers a tool. Keep this set out of training data and use separate corrected examples for tuning.

For manual testing run `python3 scripts/scenarios.py --web --port 9931` on the Pi. On the Mac, replace `pi5` with the usual SSH destination and run this command.

```sh
ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 pi5
```

Open [Pi trial](http://127.0.0.1:8787/) on the Mac. The page has one shared test session and no login. Keep it on loopback only. Use **Chat only** to judge conversational style. **Practice with tools** enables temporary jobs and memory. **New chat** keeps test notes and jobs. **Erase trial** discards the session. **Run scenarios** uses separate disposable sessions. Close both processes with Ctrl+C.

In the updated terminal and WhatsApp bridge, `/new` starts a fresh conversation for the single owner across both channels. It preserves the journal, saved notes, pending work and reminders. It does not cancel an in-flight message or flush model caches. Use it when changing topics. Local models have no memory tool. The [Pi assistant trial](PI-ASSISTANT.md) enables explicit owner commands for notes. Use `python3 -m emin note personal "I prefer tea"` and `python3 -m emin recall personal tea` for explicit local storage and lookup. Notes never automatically enter local chat.

### Optional Liquid audio on the Pi

Keep Whisper as the default. To compare [LFM3-Audio-2B](https://huggingface.co/LiquidAI/LFM3-Audio-2B-GGUF), install ffmpeg and use a separate local llama.cpp server with audio support. Keep the text model on its existing port. The Q4_K_M model plus matching Q4_K_M projector are about 1.27 GB on disk.

```sh
llama-server -m /path/to/LFM3-Audio-2B-Q4_K_M.gguf \
  --mmproj /path/to/mmproj-LFM3-Audio-2B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 9932 -c 4096 -t 4 -np 1 --jinja
```

Set `"voice_url":"http://127.0.0.1:9932/v1/chat/completions"` in your config. Set `"voice_language"` to `"auto"`, `"de"` or `"en"` for either backend. Run `python3 -m emin transcribe ./sample.ogg` before enabling voice on WhatsApp. Remove voice_url to switch back to Whisper. The adapter accepts only a local endpoint, disables proxies and redirects, and forwards no credentials or tools. Neither model reliably transcribed a synthetic German control request in local testing. Check names, numbers and negations before forwarding text. Do not configure transcripts as executable commands.
