# Roadmap

Ideas, roughly in order of how much they'd help. None of them is promised. Open an issue to claim one or to suggest another.

## Follows Haru's progress

- **New Haru versions.** Test each release (base, instruction-tuned, new quantisations), record speed and VRAM, and update the recommended tag.
- **More languages.** Haru speaks 9 languages; the app currently pins English. Add a language picker that sets `language` for the call and the matching Whisper model.
- **Custom voices.** speech.cpp can take a short reference clip. Add a per-character voice slot, with a clear consent note.
- **Longer calls.** Calls are 10 minutes now (memory barely grows). Beyond that, the question is how well Haru keeps track of a long conversation.

## App

- **Backup and restore — done in this branch.** [docs/BACKUP.md](docs/BACKUP.md) (dated JSON export of chats, characters and settings; import with validation, automatic rollback via a snapshot kept in the browser).
- **Health page — done in this branch.** [docs/SETUP-CHECKLIST.md](docs/SETUP-CHECKLIST.md) plus `GET /api/health` and a Settings checklist that reads it (Ollama / Haru / Whisper, red/amber/green).
- **Install as an app (PWA) — shell in this branch.** `manifest.json` + `sw.js` (app shell only), `media/icon.svg`, registration from `app.js`, and gateway allowlist entries are in; shell files are exempt from the gateway's `no-store` header so the service worker can cache them. Still to land: PNG icons (`media/icon-192.png`, `media/icon-512.png`) generated from the SVG on a PC — Chrome needs them before install works.
- **Background-safe rings.** Scheduled calls that still ring when the page isn't in front (a PWA with notifications). The PWA shell above is the first step; notifications are still open.
- **Read the answer aloud in Haru's voice.** "Read answer aloud" currently uses the phone's text-to-speech, not Haru — it sounds like the phone reading, not the character speaking. Route the answer back through Haru, or keep the honest label.
- **Verify the text-model warm-up.** `/api/warm` sends Ollama an empty message list; whether Ollama accepts it (or 400s and the first chat pays the cold-load cost anyway) hasn't been confirmed live. Curl it and fix the warm-up if it fails.
- **Interviewer name in transcripts.** Interview turns are still labelled "max" in the transcript and feedback, whatever character runs the interview. Use the interviewer's actual name.
- **Quiz scoring.** The quiz gives answers but keeps no score. A running score ("3/5 — nice") is a small change.
- **Person-name character defaults.** The default characters are role labels ("Companion", "Friend", "Mate", "Coach"). Person names would feel warmer on first run.
- **Call history.** Optional, off by default, stored only on the phone.
- **Accessibility.** Screen-reader pass, larger text mode, captions as the main view.
- **Translations** of the interface.

## Setup

- One-command installers for Windows and Linux.
- Docker or compose files for the gateway and Ollama (speech.cpp needs GPU passthrough).
- A tested list of GPUs and how calls feel on each.
