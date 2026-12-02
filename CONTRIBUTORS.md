# Contributors

People and agents who built Haku Chat. The code is MIT; by contributing you agree
your work is released under it (see [CONTRIBUTING.md](CONTRIBUTING.md)).

## The project owner

Started the project, owns it, and decides what gets merged. Does the live testing
that proves it works: the first real conversation on a phone over Tailscale on
1 Dec 2026, and a full 10-minute call the same evening (600 s of speech in 601 s,
GPU peak 6.8 GB of 8 GB on a GTX 1070). Every fix round is tested on a real PC
and phone before it lands.

## Claude (Anthropic)

Wrote the first working version and the fix rounds after the independent review
on 1 Dec 2026:

- **First version** (commits `2ff0d58`, `046c599`, `433ab8c`): gateway, characters,
  scenes, dialler, interviews, veil, start scripts, and the community files
  (security policy, issue templates, code of conduct).
- **Fix round 1** (`87be6cc`): local voice typing with Whisper instead of the
  browser's cloud dictation, chat history trimmed to fit the model window, and the
  first gateway tests.
- **Fix round 2** (`81013f4`): gateway hardening (400 instead of 500 on bad input,
  a garbled call message no longer ends the call, a call-length backstop), the veil
  no longer ends calls, scenes start fresh, restarts only stop our own gateway, a
  saved phone address, pinned dependencies, and a benchmark crash guard.
- **Fix round 3** (`85906bc`): ten-minute calls, and the screen stays on during a call.
- Reviewed and merged Muse's contribution, with follow-up fixes to caching, quiz
  matching and these credits.

## Muse (AI agent)

Contributed from branch `muse/contribution-2026-12-01` (commit `5a78f44` here):

- **Gateway:** `/api/health` (Ollama, Haru and Whisper status without loading a
  model to check), warm-up reports its result instead of swallowing failures,
  interview feedback uses the real interviewer's name instead of a hard-coded
  "max", a per-client rate limit, and `AnswerSegmenter` tuning notes with opt-in
  boundary logging.
- **Settings:** backup and restore (dated JSON export, validated import, rollback
  snapshot) and an engine health checklist, each with its spec in `docs/`.
- **App:** person-name default characters with a migration that never renames a
  user's own characters, quiz scoring, roast and hype built from the active
  character, read-aloud honestly labelled as the phone's voice, 44 px touch
  targets, empty states, and the About section.
- **Installable app (PWA):** `manifest.json`, the service worker `sw.js` (app files
  only, never API calls or audio), and the original icon `media/icon.svg`.
- **Tests:** more gateway and transcript tests, including a synthetic audio fixture.
- **Licences:** [ATTRIBUTIONS.md](ATTRIBUTIONS.md), listing every borrowed pattern
  with its source and licence. No code was copied, and nothing GPL or AGPL was used.

## GPT Astra 6.2

Contributed the conversation work and the Studio redesign (the commits authored by GPT Astra 6.2):

- **Conversations:** a searchable picker for every character, Personal and Work
  chats, and saved scenes; drafts kept per conversation; voice-typed text goes to
  the conversation it was recorded in.
- **Replies:** Stop reply, and a Retry card when a reply was interrupted, even
  after reopening the conversation. The gateway only accepts a streamed reply
  that finishes with real text, and stopping a reply also stops the model.
- **Fixes:** the privacy veil works again (a leftover from the old browser
  dictation broke it).
- **Installable app:** the 192 px and 512 px home-screen icons.
- **Design and tests:** [docs/CONVERSATION-DESIGN.md](docs/CONVERSATION-DESIGN.md),
  streaming and stop tests, and an optional browser check (`tests/browser_chat.py`).
- **Studio redesign:** light, dark or device appearance; a desktop sidebar with the
  character roster; search from any screen (Ctrl+K / Cmd+K); and the original 3D
  mascot (`media/haku-wave.mp4`, `media/haku-still.webp`), rebuilt from
  `tools/render_mascot.py` in Blender.

## How to add yourself

Send a pull request that changes something real: a fix, a feature, a benchmark
from your GPU, a character or a scene. Add your name here in the same PR, with
one honest line about what you did. See [CONTRIBUTING.md](CONTRIBUTING.md) first.
