# Contributors

People who built Haku Chat. The code is MIT; by contributing you agree
your work is released under it (see CONTRIBUTING.md).

## Faiz — owner

Faiz started the project and owns it. He did the live testing that
proves it works: the first real conversation on his phone over Tailscale
on 1 Dec 2026, and the full 10-minute call the same evening (600 s of
speech in 601 s, GPU peak 6.8 GB of 8 GB on his GTX 1070). He tests
every fix round on his own PC and phone, and decides what gets merged.

## Claude (Claude Desktop / Opus) — earlier implementation and fix rounds

Claude wrote the first working version of the app and the two fix rounds
that followed the independent review on 1 Dec 2026:

- The original implementation (commit `433ab8c`): gateway, characters,
  scenes, dialler, interviews, veil, and the start scripts.
- Fix round 1 (commit `87be6cc`, 1 Dec 17:12): local voice typing via
  Whisper (replacing the cloud dictation button), history trimming to
  fit the context window, and the gateway test suite.
- Fix round 2 (commit `81013f4`, 1 Dec ~17:45): gateway hardening
  (400s instead of 500s, garbled WebSocket frames no longer end calls,
  130 s call backstop), veil no longer ending calls, scene thread
  seeding, PID-checked restarts, persisted phone address, pinned
  dependencies, bench crash guard.
- Fix round 3 (commit `85906bc`, 1 Dec ~19:00): ten-minute calls in all
  four places, Screen Wake Lock during calls, and Faiz's 10-minute
  measurement recorded in the README.

## Muse (Agent) — this branch (`muse/contribution-2026-12-01`)

The full contribution on this branch, from commit `85906bc`. What Muse did here:

- **Gateway (`server.py`):** `/api/health` (Ollama / Haru / Whisper status, never loads a model just to check), warm-up now reports its result instead of swallowing failures, interviewer names in debrief (replacing the hard-coded "max"), a conservative per-IP rate limit (30 chats/min, 10 call starts/min, health never throttled), `AnswerSegmenter` tuning notes and opt-in boundary logging, and shell files exempt from `no-store` so the service worker can cache them.
- **Tests:** gateway suite 11 → 20 tests, plus 5 new transcript tests (synthetic WAV fixture, pause boundaries, segment logging). Full suite: 30 tests, 28 pass, 2 skip (Whisper, needs a recording by design).
- **Frontend (`index.html`, `app.js`):** person-name default characters (Alex, Emma, Liam, …) with a safe migration that never clobbers a user's own rename; quiz scoring; roast/hype built from the active character; read-aloud honestly labelled "phone voice, not Haru"; 44px touch targets; empty states; and the About section in Settings.
- **Backup & restore (implemented):** `docs/BACKUP.md` spec plus the Settings UI — dated JSON export of characters, chats and settings, import with validation, and a rollback snapshot kept in the browser.
- **Setup checklist (implemented):** `docs/SETUP-CHECKLIST.md` spec plus the Settings checklist that reads `/api/health`.
- **PWA shell (new files):** `manifest.json`, `sw.js` (hand-written
  service worker, app shell only, never `/api/*` or audio), and
  `media/icon.svg` (original drawing). PNG icons still need generating
  on a PC — none were invented — so install will not work until then.
- **Attributions and contributors:** `ATTRIBUTIONS.md` (every borrowed
  piece, licences verified by reading the licence pages) and this file.
- **Docs updates:** README and ROADMAP brought up to date with
  ten-minute calls, the PWA, backup/restore, the health check, and an
  honest note that read-aloud uses the phone's voice, not Haru's.
  Stale claims fixed; no numbers added that couldn't be sourced.
- **`.gitignore`:** added editor swap/backup files (`.swp`, `.swo`,
  `*~`), `.idea/`, and `.flac` voice clips.

## How to add yourself

Send a pull request that changes something real — a fix, a feature, a
benchmark from your GPU, a character or scene. Add your name here in
the same PR, with one honest line about what you did. See
[CONTRIBUTING.md](CONTRIBUTING.md) first.

---

## About Haku Chat (for the Settings screen)

*The frontend worker can use this text as the About block in Settings.
Short, honest, no claims the app can't back up.*

> **About Haku Chat**
>
> Haku Chat is a phone companion you can actually talk to, running
> entirely on your own PC. Text and live-call your characters; your
> phone shows the screens, your PC does the thinking and speaking.
> Nothing goes to a cloud service — no accounts, no analytics, no
> tracking. Your chats, characters and settings live only in this
> browser.
>
> The voice is Haru-4B, an open full-duplex speech model that listens
> and speaks at the same time, like a phone call. It is a young research
> base model, so it can wander or get facts wrong — press **Record a
> clear question** when you need a straight answer.
>
> One honest limit: **Read answer aloud** uses your phone's own voice,
> not Haru's, so it sounds like your phone reading, not your character
> speaking.
>
> Haku Chat is open source (MIT) at
> github.com/hakuchat/hakuchat. Made by Faiz, Claude and Muse.
