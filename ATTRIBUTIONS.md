# Attributions

Everything Haku Chat borrows, and what was actually taken. If something is
listed as "inspiration only", no code was copied from it — it shaped a
design decision and nothing more. Nothing in this project is copied from
a GPL or AGPL source.

## Code and models actually used

| What | Source | Licence | What was taken / adapted | Where it lives |
| --- | --- | --- | --- | --- |
| Haku Chat's own code | This repo | MIT ([LICENSE](LICENSE)) | — | All files |
| Haru-4B | https://huggingface.co/higurashi-ai/Haru-4B by higurashi-ai | Apache 2.0 (weights) | The voice model itself, run as `haru-4b:q8_0` through speech.cpp. No model code is in this repo. Released as a research base model — read the model card before any commercial use. Only clone a voice you have the right to use. | Referenced by `HARU_MODEL` / `-Model`; run by `Start-Haru.ps1` / `start.sh` |
| speech.cpp | https://github.com/nyosegawa/speech.cpp | MIT | The voice engine binary (not vendored — installed by the user). The gateway talks to its `/v1/dialogue` WebSocket and the start scripts poll its `/health`. | `server.py`, `Start-Haru.ps1`, `start.sh` |
| faster-whisper | https://github.com/SYSTRAN/faster-whisper | MIT | Runtime dependency: Whisper `base.en` transcription on CPU for interviews and clear questions. | `requirements.txt`, `server.py` |
| aiohttp | https://github.com/aio-libs/aiohttp | Apache 2.0 | Runtime dependency: the gateway's HTTP server and client. | `requirements.txt`, `server.py` |
| Ollama | https://ollama.com | MIT (Ollama source; each model has its own licence) | Runtime dependency: text chat, work mode and interview feedback. Default model `lfm3:1.7b-q4_K_M` — check your chosen model's own licence. | `server.py` (`HARU_TEXT_MODEL`) |
| Tailscale | https://tailscale.com | Proprietary (free for personal use) | Not code — the private network the phone reaches the PC over. No Tailscale code is in this repo. | Setup only; see README step 4 |

## Patterns taken (idea and shape, not verbatim code)

| What | Source | Licence | What was taken / adapted | Where it lives |
| --- | --- | --- | --- | --- |
| simple-pwa PWA pattern | https://github.com/dev-n-coffee/simple-pwa | MIT (licence text in that repo's README, "Copyright by Dev + Coffee") | The minimal PWA shape only: a manifest, a service worker with install/activate/fetch that precaches an app shell, and registration from the app script. `manifest.json` and `sw.js` here were written by hand for this app; no code was copied from that repo. | `manifest.json`, `sw.js`, `media/icon.svg` |
| Zoned backup pattern | https://github.com/alarboulletmarin/zoned | MIT | The backup design only: one dated JSON file holding all local data, import with validation, a merge-vs-replace choice, and automatic rollback if the import fails. `docs/BACKUP.md` is an original spec written for Haku Chat's storage keys; no Zoned code was copied. | `docs/BACKUP.md` |
| LibreChat export pattern | https://github.com/LibreChat-AI/LibreChat (main repo) | MIT | The export idea only: conversations exported as plain, readable JSON the user can inspect. `docs/BACKUP.md` is an original spec; no LibreChat code was copied. Note: LibreChat's separate admin-panel repo is AGPL-3.0 — nothing was taken from it, and nothing AGPL is in this project. | `docs/BACKUP.md` |

## Test fixture source

| What | Source | Licence | What was taken / adapted | Where it lives |
| --- | --- | --- | --- | --- |
| `jfk.wav` test recording | https://github.com/ggml-org/whisper.cpp (`samples/jfk.wav`) | Public domain (11 seconds of President Kennedy's 1961 inaugural address, shipped in the whisper.cpp sample set; whisper.cpp itself is MIT) | Suggested source for the `tests/question.wav` fixture the Whisper tests need (see review note S9). Not committed — `.gitignore` excludes `*.wav`. Contributors supply their own recording. | `tests/test_transcript.py` (skips without it) |

## Inspiration only — no code copied

These shaped how Haku Chat thinks about voice, but no code, model, or
asset was taken from any of them. They are listed so nobody mistakes a
similar idea for a borrowed implementation.

- **Pipecat** (https://github.com/pipecat-ai/pipecat, BSD-2-Clause) —
  the pipeline idea of small voice services composed together. Haku
  Chat's gateway + engines are its own, much smaller version of that
  shape.
- **Voice Agent Starter / LiveKit Agents** — the pattern of a thin
  client over a realtime voice session.
- **Moshi** (Kyutai, CC-BY-4.0 for the model) — an earlier full-duplex
  speech model; the reference point Haru-4B was compared against when
  choosing the voice engine.
- **VibeVoice** (Microsoft, MIT) — the acoustic tokenizer Haru-4B's
  audio codec is based on (per the Haru-4B model card). Used inside
  Haru, not by this repo directly.
- **Silero VAD** (MIT) — voice-activity detection, bundled inside
  speech.cpp. Haku Chat does not call it directly; the interview
  transcript segmentation in `server.py` (`AnswerSegmenter`) is original
  code written for this project.
- **Kokoro** (Apache 2.0) — a text-to-speech model considered for
  read-aloud. Not used: read-aloud in this app is the phone's own
  text-to-speech, not a model voice (see README, Known limits).

The [conversation design](docs/CONVERSATION-DESIGN.md) compares SillyTavern, Open WebUI and Moshi. It links to their implementations. The conversation picker and recovery logic were written for Haku Chat.

## Mascot and icon artwork

- `media/haku-wave.mp4` and `media/haku-still.webp` are original renders made for Haku Chat. The editable scene is in `tools/render_mascot.py` (MIT). The character is built from ellipsoids with a coral shell, cream eyes and a marigold antenna.

- `media/agent-face.svg` and `media/agent-mouth.svg`: original drawings
  for this project, CC0.
- `media/icon.svg`: original drawing for this project, CC0 — the source
  for the 192/512 PNG icons in the manifest, generated on a PC (see
  CONTRIBUTING.md). No artwork was copied from anywhere.

## If you add something borrowed

Add a row here with the source URL, the licence (verified by reading the
licence page, not from memory), what was taken, and where it lives. If
you only took the idea, say "inspiration only, no code copied". Never
list a GPL/AGPL item as copied — flag it to a maintainer first.
