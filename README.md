# Haku Chat

**A phone companion that you can actually talk to, running entirely on your own PC.**

Haku Chat is a mobile web app with characters you can text and live-call by voice. The voice side is powered by [Haru-4B](https://huggingface.co/higurashi-ai/Haru-4B), an open *full-duplex* speech model. Full-duplex means it listens and speaks at the same time, the way a phone call works. That's different from push-to-talk voice assistants. You can interrupt it, and it can say "mm-hm" while you talk.

Nothing goes to a cloud service. Your phone shows the screens and sends microphone audio to your PC over your own private network. The PC does all the thinking and speaking.

> **Status: early and experimental.** It works end to end on one home PC (an 8 GB GTX 1070). Haru-4B is a young *base* model, so its words can wander. As Haru and the community improve, Haku Chat gets better. See [How it grows](#how-it-grows).

---

## What you can do

| Tab | What it's for |
| --- | --- |
| **Chat** | Text with a character (friend, coach, interviewer, your own creation). Replies stream in word by word. A **Work** mode uses a project brief you paste in, kept separate from casual chat. A small robot mascot reacts while it thinks. Replies can be read aloud using your phone's own voice — not Haru's voice (see Known limits). |
| **Call** | **Live call:** talk to a character by voice through Haru, up to ten minutes per call. **Ring me later:** schedule an incoming call ("Mum" in 30 seconds, handy for escaping a meeting); your mic turns on only if you answer. **Interview practice:** a character interviews you for a job you describe, writes down your answers (optional, in memory only), then gives written feedback. **Pretend dialler:** type any number and it reaches your character. |
| **Fun** | Role-play scenes, a quiz, a story you write together, a gentle roast, a hype-up, an excuse generator, and a privacy "veil" that turns the screen into a dull shopping list in one tap. |
| **Settings** | App name, what characters call you, mascot name, which character runs interviews, and a full character editor (name, role, personality, first line, device voice, colour). **Backup & restore** (new in this branch — spec in [docs/BACKUP.md](docs/BACKUP.md)): export chats, characters and settings to a dated JSON file from Settings, and import one back with validation and automatic rollback. |

During a live call you can also press **Record a clear question**. Haru goes quiet, your question is transcribed on the PC, and a text model answers it. This is useful when you need a straight answer, not chit-chat.

---

## How it works

```
 Phone browser  ── HTTPS over Tailscale (private to your devices) ──►  server.py  (gateway, PC, port 8843)
                                                                           │
                  text chat, work mode, interview feedback ───────────────┼──► Ollama  (small text model, port 11434)
                  live voice calls (audio streamed both ways) ────────────┼──► speech.cpp running Haru-4B  (GPU, port 8842)
                  opt-in transcripts / clear questions ───────────────────┘──► Whisper base.en  (CPU, in memory only)
```

| Part | Job | Why it's built this way |
| --- | --- | --- |
| `index.html`, `app.js`, `mascot.js` | Every screen. Characters, chats and settings are saved in the phone's browser. | One page, no build step, nothing to compile. Edit and reload. |
| `capture.js` | Streams the microphone as raw audio in small, steady chunks. | Haru needs a smooth, steady stream (at the phone's own sample rate, usually 48 kHz, which the app tells Haru). The browser's usual recorder sends bursts, which makes calls stutter. |
| `server.py` | Serves the app; relays calls to Haru; sends chat to Ollama; runs Whisper only when you opt in. | Haru and Ollama listen only on the PC. The gateway is the single, guarded door: it checks the host and origin, and serves only a fixed list of files. It also warms the text model on load (`/api/warm` — start loading while you read the screen). A `GET /api/health` endpoint (Ollama up? Haru up? Whisper ready?) is new in this branch — spec in [docs/SETUP-CHECKLIST.md](docs/SETUP-CHECKLIST.md), and the Settings screen shows its result. |
| `manifest.json`, `sw.js` | Installable app (PWA): the phone can add Haku Chat to its home screen and open it full-screen. | The service worker caches only the app shell (`/`, `index.html`, `app.js`, `capture.js`, `mascot.js`, `manifest.json`, the two mascot SVGs). It never caches `/api/*`, `/v1/*` or audio — calls and chats are always live. See [Install as an app](#install-as-an-app). |
| Tailscale Serve | Gives your PC a private HTTPS address that only your devices can reach. | Phones only allow the microphone on HTTPS. Tailscale gives you HTTPS without opening anything to the internet. |
| `Start-Haru.ps1` / `start.sh` | Starts the voice engine and the gateway. `-Restart` (or `./start.sh restart`) restarts only the gateway, and never stops another program. | Reloading Haru takes about 6.6 GB of GPU memory and a while; the gateway restarts in seconds. |

**Measured on one test PC** (GTX 1070 8 GB, Haru-4B Q8_0, speech.cpp 0.11.3). Your numbers will differ. The Whisper time and frame timing come from `tests/bench_haru_with_stt.py` and `tests/test_transcript.py` (bring your own recording); the other rows were one-off measurements by hand, with no script yet.

| Check | Result |
| --- | --- |
| Haru speaking speed | 8.5 s of speech made in 4.4 s (about 2× real time) |
| Network round trip, same PC over Tailscale HTTPS | 62 ms median |
| Whisper transcribing an 8.4 s answer on the CPU | 0.6 s |
| Haru's frame timing while Whisper runs | Unchanged (128 ms median gap for a 133 ms frame) |
| First text reply once the model is loaded | About 0.2 s to the first words |
| A full 10-minute call | 600 s of speech in 601 s; GPU memory +410 MB at the start, then about +2 MB a minute (peak 6.8 GB of 8 GB) |

---

## What you need

| Item | Notes |
| --- | --- |
| A PC with a GPU, about 8 GB VRAM | For Haru-4B Q8_0 (6.6 GB). Lower-bit versions gave garbled speech in testing, so start with Q8_0. |
| [speech.cpp](https://github.com/nyosegawa/speech.cpp) | Runs Haru. Vulkan (most GPUs), CUDA, Metal or CPU. |
| [Ollama](https://ollama.com) with a small chat model | Default `lfm3:1.7b-q4_K_M`. Any small model works; set `HARU_TEXT_MODEL`. |
| Python 3.10+ | For the gateway. Packages are in `requirements.txt`. |
| [Tailscale](https://tailscale.com) on the PC and the phone | So your phone can reach the PC privately over HTTPS. |

## Quick start

> Using an AI coding agent (Claude Code, Codex, Copilot, Cursor…)? Point it at [AGENTS.md](AGENTS.md). It has step-by-step setup with checks, written for agents.

1. **Get the code and Python packages**
   ```
   git clone https://github.com/HakuChat/HakuChat.git && cd HakuChat
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt      (Windows)
   .venv/bin/pip install -r requirements.txt          (Linux/macOS)
   ```
2. **Text model:** install Ollama, then `ollama pull lfm3:1.7b-q4_K_M` (or another small model; see AGENTS.md).
3. **Voice engine:** install speech.cpp, run `speech devices` to find your GPU's name (for example `Vulkan0`), then start once so it downloads Haru:
   ```
   .\Start-Haru.ps1 -Device Vulkan0                    (Windows)
   HARU_DEVICE=Vulkan0 ./start.sh                     (Linux/macOS)
   ```
4. **Phone access:** with Tailscale on both devices:
   ```
   tailscale serve --bg --https=8844 http://127.0.0.1:8843
   ```
   Then save the address your phone will open, and restart the gateway:
   ```
   Set-Content .haru\phone-host.txt your-pc.your-tailnet.ts.net:8844   (Windows PowerShell)
   echo your-pc.your-tailnet.ts.net:8844 > .haru/phone-host.txt        (Linux/macOS)
   .\Start-Haru.ps1 -Restart                                           (Linux/macOS: ./start.sh restart)
   ```
   The file survives restarts. `HARU_PHONE_HOST`, if set, takes priority. If your phone gets "This address is not set up", `.haru/app.log` names the address it tried.
5. On your phone, open `https://your-pc.your-tailnet.ts.net:8844`, go to **Settings**, enter your name, and press **Call**.

## Install as an app

Haku Chat is installable on your phone's home screen (a PWA). Open it in
the phone browser, then **Add to Home Screen** (Android) or **Share →
Add to Home Screen** (iPhone). It opens full-screen, like a normal app.

What ships in this branch: `manifest.json` and `sw.js` (app-shell
service worker, cache name `haku-chat-v1` — bump it on any release that
changes a shell file), plus the icon source `media/icon.svg`. Two pieces
are still landing, so install works once they do:

- The service worker has to be registered from `app.js` and the two
  files added to the gateway's allowlist in `server.py` — wiring in
  progress on this branch.
- The 192 and 512 PNG icons (`media/icon-192.png`, `media/icon-512.png`)
  have to be generated from `media/icon.svg` on a PC. No placeholder
  PNGs were committed; until they exist, install may fall back to the
  SVG icon or may not be offered at all, depending on the phone.

One thing to verify on the phone: the gateway sets `Cache-Control:
no-store` on every response, and that may stop the service worker
caching the shell. If the app doesn't install or keeps serving an old
version after an update, the shell files need exempting from `no-store`
in `server.py` — that is a gateway change, not a phone problem.

## Settings (environment variables)

| Variable | Default | What it does |
| --- | --- | --- |
| `HARU_PHONE_HOST` | *(from `.haru/phone-host.txt`, else PC only)* | The `host:port` your phone opens. Any other host is refused. |
| `HARU_PORT` | `8843` | Gateway port. |
| `HARU_TEXT_MODEL` | `lfm3:1.7b-q4_K_M` | Ollama model for chat and work. |
| `HARU_DEBRIEF_MODEL` | same as text model | Model that writes interview feedback. |
| `HARU_STT_MODEL` | `base.en` | Whisper size name (downloads once, about 140 MB) or a local folder. |
| `HARU_OLLAMA_URL` / `HARU_VOICE_URL` | `http://127.0.0.1:11434` / `:8842` | Where the engines listen. Keep them on the same PC. |
| `HARU_SPEECH_EXE`, `HARU_DEVICE`, `HARU_MODEL` | `speech`, `Vulkan0`, `haru-4b:q8_0` | Used by the start scripts. |

---

## Privacy

- Everything runs on your PC. No accounts, no analytics, no cloud APIs.
- Chats, characters and settings live in your phone's browser storage. Clearing site data removes them.
- Call audio is streamed live and **not recorded**. The only exception is when you tick **Write down my answers** for an interview, or press **Record a clear question**. Then Whisper transcribes on the PC, in memory only, and nothing is written to disk.
- Your microphone turns on only when you press Call or answer an incoming call. Declining keeps it off.
- The gateway listens only on `127.0.0.1`. Tailscale Serve is the only way in, and only your own devices can use it.
- There is no login: being on your tailnet *is* the key. Anyone you add to your tailnet can open the app, use the mic and read chats saved on that device, so only share your tailnet with people you'd trust with that.

## Known limits

- **One live call at a time.** Haru holds a single conversation.
- **Ten minutes per call.** Plenty for a conversation, and a stuck call can't hold Haru for long. Call again to continue.
- **"Read answer aloud" is your phone's voice, not Haru's.** After a clear question, the answer is read by your phone's text-to-speech voice, so it sounds like your phone reading, not your character speaking. Routing the answer back through Haru's voice is on the [roadmap](ROADMAP.md).
- **The text-model warm-up is unverified.** The app asks the gateway to start loading the text model on page load (`/api/warm`), but whether Ollama accepts that empty warm-up request hasn't been confirmed live — the first chat may still pay the cold-load cost. See the roadmap.
- **Keep the page in front.** The screen stays on during a call, but switching apps or pressing the power button ends it, and scheduled rings only fire while the page is open.
- **English only for now,** although Haru itself speaks 9 languages; see the roadmap.
- **Haru is a base model,** not an assistant. It's great at conversational rhythm but can drift off-topic or get facts wrong. Use **Record a clear question** when you need accuracy.

---

## How it grows

Haku Chat is a thin, readable shell around open models, so it improves on three tracks:

1. **Haru gets better.** Each new Haru release (instruction-tuned versions, better voices, smaller quantisations) can be dropped in by changing one model tag. The app doesn't need rewriting.
2. **The engines get faster.** speech.cpp, Ollama and Whisper all move quickly. Faster engines mean lower latency and smaller GPUs.
3. **The community adds to it.** New characters, scenes, call modes, languages, accessibility work and translations are mostly plain HTML and JavaScript, so a first contribution can be small. See [ROADMAP.md](ROADMAP.md) for ideas and [CONTRIBUTING.md](CONTRIBUTING.md) for how to send them.

If you try a new Haru version, a different GPU or another text model, please share your numbers in an issue. Real-world measurements are the most useful thing anyone can contribute.

## Contributors

- **The project owner** — started the project and does the live testing on a GTX 1070, including the first real phone call and the full 10-minute call.
- **Claude (Anthropic)** — the original implementation and three fix rounds (local voice typing, gateway hardening, ten-minute calls).
- **Muse (AI agent)** — the engine health check, backup and restore, the installable app shell (PWA), quiz scoring, person-name characters, interviewer names in feedback, extra tests, and ATTRIBUTIONS.md.

See [CONTRIBUTORS.md](CONTRIBUTORS.md) for the full list and what each person did, and [ATTRIBUTIONS.md](ATTRIBUTIONS.md) for every borrowed piece and its licence.

## Community

- **Questions and setup help:** [Discussions → Q&A](https://github.com/HakuChat/HakuChat/discussions/categories/q-a)
- **Show your setup** (GPU, Haru version, how calls felt): [Discussions → Show and tell](https://github.com/HakuChat/HakuChat/discussions/categories/show-and-tell)
- **Ideas:** [Discussions → Ideas](https://github.com/HakuChat/HakuChat/discussions/categories/ideas)
- **Bugs:** [Issues](https://github.com/HakuChat/HakuChat/issues). **Security problems:** see [SECURITY.md](SECURITY.md).

## Credits and licences

- **Haku Chat code:** MIT ([LICENSE](LICENSE)). Mascot drawings in `media/`: CC0.
- **[Haru-4B](https://huggingface.co/higurashi-ai/Haru-4B)** by higurashi-ai: Apache 2.0. Its model card describes it as released for research; read it before any commercial use. Only clone a voice you have the right to use.
- **[speech.cpp](https://github.com/nyosegawa/speech.cpp):** MIT. **[faster-whisper](https://github.com/SYSTRAN/faster-whisper):** MIT. **[aiohttp](https://github.com/aio-libs/aiohttp):** Apache 2.0.
- Your chosen Ollama model has its own licence; check it before you use it.
- Full list, including the PWA, backup and export patterns and the inspiration-only references: [ATTRIBUTIONS.md](ATTRIBUTIONS.md).

Haku Chat is an independent community project and is not affiliated with the Haru, speech.cpp, Ollama or Tailscale teams.
