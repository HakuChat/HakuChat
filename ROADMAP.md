# Roadmap

Ideas, roughly in order of how much they'd help. None of them is promised. Open an issue to claim one or to suggest another.

## Follows Haru's progress

- **New Haru versions.** Test each release (base, instruction-tuned, new quantisations), record speed and VRAM, and update the recommended tag.
- **More languages.** Haru speaks 9 languages; the app currently pins English. Add a language picker that sets `language` for the call and the matching Whisper model.
- **Custom voices.** speech.cpp can take a short reference clip. Add a per-character voice slot, with a clear consent note.
- **Longer calls.** Calls are 10 minutes now (memory barely grows). Beyond that, the question is how well Haru keeps track of a long conversation.

## App

- **Backup and restore.** Export chats, characters and settings to a file, and import them on another phone.
- **Health page.** One screen showing whether Ollama, Haru and Whisper are up, with the fix for each problem.
- **Background-safe rings.** Scheduled calls that still ring when the page isn't in front (a PWA with notifications).
- **Call history.** Optional, off by default, stored only on the phone.
- **Accessibility.** Screen-reader pass, larger text mode, captions as the main view.
- **Translations** of the interface.

## Setup

- One-command installers for Windows and Linux.
- Docker or compose files for the gateway and Ollama (speech.cpp needs GPU passthrough).
- A tested list of GPUs and how calls feel on each.
