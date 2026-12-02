# AGENTS.md — setting up Haku Chat for someone

Notes for AI coding agents (Claude Code, Codex, Copilot, Cursor and similar) helping a person install, run or change Haku Chat. A human can follow them too. The README explains *what* it is; this file is the *do this, then check that* version.

## Ground rules

- **Ask before anything heavy or outward-facing.** That includes downloading multi-GB models, starting GPU work, installing system software, changing Tailscale settings, or exposing a port. Say what it is, how big it is, and why it's needed.
- **Never expose the gateway to the public internet.** It has no login; its protection is that only the user's own devices can reach it. Use `tailscale serve`, **never `tailscale funnel`**, port-forwarding or `0.0.0.0`.
- **Keep the engines on loopback.** speech.cpp (8842) and Ollama (11434) must listen on `127.0.0.1`.
- Don't add telemetry, cloud APIs or accounts. "Everything stays on your PC" is the point of the project.
- Don't commit `.haru/`, `.venv/`, model files, recordings or anything personal (`.gitignore` covers the usual ones).
- Only kill processes you started. The user may already be running speech.cpp or Ollama for other things.

## 1. Check the machine

| Check | Command | Good result |
| --- | --- | --- |
| Python 3.10+ | `python --version` | 3.10 or newer |
| GPU and free VRAM | `nvidia-smi`, or the OS GPU monitor | About 7 GB free for Haru-4B Q8_0 |
| Ollama | `curl http://127.0.0.1:11434/api/version` | JSON with a version |
| speech.cpp | `speech --help` (or the full path to `speech.exe`) | Help text |
| Tailscale | `tailscale status` | The PC and the phone both listed |

If there's no GPU with about 8 GB, say so plainly. Haru will be too slow on CPU for live calls, and smaller quantisations gave garbled speech in testing. Text chat still works without Haru.

## 2. Install

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip ...
```

**Text model.** Default is `lfm3:1.7b-q4_K_M`. If `ollama pull lfm3:1.7b-q4_K_M` fails (the tag isn't in the registry), pick another small instruct model the user agrees to (for example a 1–4B Qwen, Llama or Gemma). Set `HARU_TEXT_MODEL` to its tag, then check a reply:

```sh
curl -s http://127.0.0.1:11434/api/chat -d '{"model":"<tag>","messages":[{"role":"user","content":"Say ok."}],"stream":false,"think":false}'
```

The gateway always sends `"think": false`, so thinking models don't burn their whole reply budget thinking. If the model rejects that field, tell the user and choose a different model rather than removing the flag.

**Voice model.** `speech devices` lists the GPUs. Pick the one with the most free VRAM and **confirm with the user** before the first run, because it downloads about 6.6 GB and loads the GPU. Then:

```sh
./start.sh                        # Linux/macOS, with HARU_DEVICE=<name>
.\Start-Haru.ps1 -Device <name>   # Windows, or -SpeechExe C:\path\speech.exe if not on PATH
```

Check: `curl http://127.0.0.1:8842/health` returns 200, and `.haru/voice.log` shows no errors. If you see "device lost", try the next device name.

**Whisper.** The first interview transcript or clear question downloads Whisper `base.en` (about 140 MB). To do it up front:
`.venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cpu', compute_type='int8')"`

## 3. Phone access

```sh
tailscale serve --bg --https=8844 http://127.0.0.1:8843
tailscale serve status            # note the https://<name>.ts.net:8844 address
```

Write `<name>.ts.net:8844` into `.haru/phone-host.txt` (or set `HARU_PHONE_HOST`, which takes priority), then restart the gateway (`Start-Haru.ps1 -Restart` or `./start.sh restart`). The file keeps it across restarts from new terminals. The gateway refuses any other host name, and logs the refused name to `.haru/app.log`; that's deliberate.

## 4. Verify before saying "done"

| Test | How | Pass |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m unittest tests.test_gateway tests.test_transcript -v` | All pass (the Whisper speed test skips unless `tests/question.wav` exists) |
| Page | `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8843/` | 200 |
| PWA files | `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8843/manifest.json` and `/sw.js` | 200 for both |
| Health endpoint | `curl -s http://127.0.0.1:8843/api/health` | 200 with `ok`, `ollama`, `haru`, `whisper` fields — see [docs/SETUP-CHECKLIST.md](docs/SETUP-CHECKLIST.md) for the contract. |
| Files are locked down | Request `/server.py` | 404 |
| Streamed chat | `curl -N -X POST http://127.0.0.1:8843/api/chat -H "Content-Type: application/json" -d '{"mode":"chat","stream":true,"messages":[{"role":"user","content":"hi"}]}'` | Lines of `{"text":...}` ending in `{"done":true}` |
| Phone | User opens the HTTPS address, presses **Call** | Hears the character, captions appear, End turns the mic indicator off |

Tell the user plainly what you couldn't test, usually the phone itself: speaker echo, Wi-Fi vs mobile data, interrupting.

## Map of the code

| File | Contents |
| --- | --- |
| `server.py` | aiohttp gateway: `guard` middleware (host, origin and content-type checks), `/api/chat` (streams NDJSON), `/api/warm`, `/api/debrief`, `/api/question-audio`, the `/v1/dialogue` WebSocket relay to Haru (with the opt-in `AnswerSegmenter` transcript), and a fixed file allowlist in `asset()`. Add any new static file to that allowlist. `/api/health` is implemented per `docs/SETUP-CHECKLIST.md`. |
| `manifest.json`, `sw.js` | PWA shell: manifest plus a service worker that precaches only the app shell (never `/api/*`, `/v1/*` or audio). Bump the `CACHE` name in `sw.js` on any release that changes a shell file. PNG icons (`media/icon-192.png`, `media/icon-512.png`) are generated from `media/icon.svg` on a PC — don't invent them. |
| `docs/BACKUP.md`, `docs/SETUP-CHECKLIST.md` | Backup/restore and the setup checklist are implemented against these specs — keep the format in step with them, don't improvise. |
| `ATTRIBUTIONS.md`, `CONTRIBUTORS.md` | Every borrowed piece with source and licence; who built what. Add a row here when you borrow something. |
| `index.html` | Screen markup and the original script: characters, scenes, dialler, call overlay, `showView`. |
| `app.js` | Chat history and streaming, settings and identity, live calls (`startLive` / `hangup`), clear-question mode, interview practice and feedback. |
| `studio.css`, `studio.js` | Responsive workspace, theme, roster, conversation starters and motion preferences. |
| `mascot.js` | Mascot state and call activity indicator. The silent 3D loop and offline poster live in `media/`. |
| `capture.js` | AudioWorklet that turns the mic into 16-bit PCM chunks. |
| `Start-Haru.ps1`, `start.sh` | Start the voice engine and gateway. |

The Haru WebSocket protocol (the `start` message fields such as `persona`, `situation`, `other_name`, `speak_first`, `max_seconds`, and the binary audio frames) is documented in the [speech.cpp server reference](https://github.com/nyosegawa/speech.cpp/blob/main/docs/server.md).

## Upgrading Haru

1. Read the new model card: licence, size, languages, any changed protocol fields.
2. Set `HARU_MODEL` (or `-Model`) to the new tag and restart the voice engine. Changing models needs a full restart, not `-Restart`.
3. Run the checks in step 4, then share the numbers in an issue (GPU, quant, speed, how calls felt).
