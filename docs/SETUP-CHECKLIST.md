# First-run setup checklist — spec

Status: **implemented in this branch** — `GET /api/health` exists and the Settings screen shows its result. This document is the contract it follows. It reuses the
checks in `AGENTS.md` §1 and §4 (same commands, same pass conditions), and
it is driven by the new `GET /api/health` endpoint. Do not hand-roll the checks in the frontend — the phone
cannot see the PC's processes, GPU or Ollama directly; only the gateway
can ask them.

## What it is

A first-run screen (and a "Check setup" action in Settings afterwards)
that walks the user through five stages and shows each check as
**green** (working), **amber** (working but degraded — usable, fix when
you can), or **red** (broken — fix this before going on). A red check
blocks the stage after it: the checklist is fail-closed, so the user is
never told "done" while something essential is down.

## The `/api/health` contract (for the backend worker)

`GET /api/health`, same host/origin guard as the other endpoints, no
request body, JSON response. Proposed shape — the backend worker may
extend it, but must not rename these fields once the UI depends on them:

```json
{
  "ok": true,
  "gateway": "ok",
  "ollama": "ok",
  "haru": "ok",
  "whisper": "ready",
  "textModel": "lfm3:1.7b-q4_K_M",
  "voiceModel": "haru-4b:q8_0",
  "detail": {
    "ollama": "Ollama 0.x up, model lfm3:1.7b-q4_K_M loaded",
    "haru": "speech.cpp answering on 127.0.0.1:8842",
    "whisper": "base.en downloaded, loads on first use"
  }
}
```

Field values:

| Field | Values | Meaning |
| --- | --- | --- |
| `ok` | `true` / `false` | `true` only when `ollama` and `haru` are both `ok`. Whisper being `not-loaded` does not fail the whole check (it downloads on first use). |
| `gateway` | `ok` | The gateway answered at all. If the request fails, the UI shows the gateway itself as red. |
| `ollama` | `ok` / `down` / `wrong-model` | `down`: nothing answers on the Ollama URL. `wrong-model`: Ollama answers but the configured text model isn't pulled. |
| `haru` | `ok` / `down` / `busy` | `down`: nothing answers on the voice URL. `busy`: Haru answers but is already in a call (single conversation at a time). |
| `whisper` | `ready` / `not-loaded` / `down` | `ready`: model file present. `not-loaded`: not downloaded yet — first interview/clear question downloads ~140 MB. `down`: Whisper failed to load when tried. |

The endpoint must answer fast (under ~2 s) and must not start a model
load itself: a health check that triggers a 6.6 GB load would be worse
than no check. It probes; it does not start engines. It must never
return GPU memory figures, file paths or error internals — short status
strings only.

Until `/api/health` exists, the checklist UI must not pretend to check
anything: show "Health check not available yet — run the checks in
AGENTS.md §4 by hand" and link to it. Never show a green tick the app
did not earn.

## Stages

### 1. Preflight — is the PC ready?

These are the `AGENTS.md` §1 checks, surfaced on the phone. The gateway
reports them from what it can see; anything it cannot see says so
instead of guessing.

| Check | Green | Amber | Red | Fix shown |
| --- | --- | --- | --- | --- |
| Python + gateway | Gateway answering | — | Gateway not answering | "Start the gateway: `.\Start-Haru.ps1` (Windows) or `./start.sh`." |
| GPU + free VRAM | ~7 GB free (Haru-4B Q8_0 fits) | 4–7 GB free (text chat works; calls may struggle) | No GPU, or under 4 GB free | "Haru needs about 7 GB free VRAM. Close other GPU apps, or use text chat only." |
| Ollama | Up, text model pulled | Up, model not pulled | Not answering | "Start Ollama, then `ollama pull <model>`." |
| speech.cpp / Haru | Answering on :8842 | Answering but busy (in a call) | Not answering | "Start the voice engine: `.\Start-Haru.ps1 -Device <name>`." |
| Tailscale | Phone reached the gateway over HTTPS (this is proof it works) | — | Phone can't reach the gateway | "Check Tailscale is on for both devices and `tailscale serve` is running (README step 4)." |

Notes: the Tailscale check is trivially green whenever the checklist
loads at all — the phone is already talking to the gateway. Say that
plainly ("You're connected — this check passed by getting here") rather
than dressing it up as a test. GPU VRAM comes from the gateway running
`nvidia-smi` (or the OS equivalent) — if the gateway can't measure it,
the row shows amber "Couldn't measure — check free VRAM by hand" and
never green.

### 2. Engine checks — does each engine answer properly?

One row per engine, driven by `/api/health`:

- **Text model (`/api/chat`):** green when a real streamed reply comes
  back to a "Say ok." probe. This is the `AGENTS.md` §4 streamed-chat
  check, run once by the gateway on demand. Red means Ollama is up but
  the model won't answer (wrong tag, out of memory) — different fix from
  "Ollama is down", so show it differently.
- **Voice engine (`/v1/dialogue` reachable):** green when the gateway
  can open the Haru WebSocket. It does not start a call — it connects
  and closes immediately.
- **Whisper:** green when the model file is present (`ready`), amber
  when `not-loaded` ("Will download ~140 MB on first use — fine to carry
  on"), red only when a load was attempted and failed.

### 3. Real connection test — a call, for real

No checklist is done until a human has heard the character. This stage
is a button, not an automatic check:

> **Press Call and say hello.** You should hear your character answer
> and see captions appear. Press End — the mic indicator must turn off.

Green only when the user confirms "I heard them" (a checkbox after the
call, or the app noticing a call that lasted over 10 seconds and ended
cleanly). Until then this stage stays amber: "Not tested yet". This is
the `AGENTS.md` §4 phone check, and it is the only check that cannot be
automated — speaker echo, Wi-Fi vs mobile data, and interrupting can
only be judged by a person.

### 4. Fail-closed security — the "don't" list, checked not assumed

These are configuration facts, shown as pass/fail with the reason:

| Check | Green | Red | Fix shown |
| --- | --- | --- | --- |
| Gateway on loopback only | Listening on `127.0.0.1` | Listening on `0.0.0.0` or another address | "Restart the gateway — it must never listen on all addresses (SECURITY.md)." |
| Engines on loopback only | Ollama + Haru URLs are `127.0.0.1` | Either points off the PC | "Set `HARU_OLLAMA_URL` / `HARU_VOICE_URL` back to loopback." (The gateway already warns about this on start; surface it here too.) |
| No public exposure | Tailscale Serve in use; no funnel, no port-forward | `tailscale funnel` or a forwarded port detected where the gateway can see it | "Use `tailscale serve`, never `funnel` (AGENTS.md ground rules)." |
| Phone address set | `.haru/phone-host.txt` or `HARU_PHONE_HOST` present | No phone address — only this PC can open the app | "Save the address (README step 4) or the app stops working after a restart." |

If the gateway cannot determine a row (for example it cannot see the
Tailscale configuration), the row shows amber "Couldn't check — verify
by hand" and links to `SECURITY.md`. A row that can't be checked is
never green.

### 5. Done

Shown only when stages 1, 2 and 4 are all green and stage 3 is
confirmed by the user:

> **You're set up.** Text chat, live calls, interviews and clear
> questions should all work. If something later stops working, come
> back here — Settings → Check setup — and it will tell you which
> engine is down and what to do.

If anything is amber, the Done screen still appears but says which
rows are amber and what they mean ("Whisper will download on first use
— that's fine"). If anything is red, there is no Done screen: the
failing stage stays open with its fix.

## UI text (draft for the frontend worker)

- Screen title: **"Is everything working?"** — not "Diagnostics" or
  "Health". Plain words, per CONTRIBUTING.md.
- Each row: the check name, one-line status in plain words, and — only
  when red or amber — the fix, as a sentence, not an error code.
  Example red row: "Voice engine isn't answering. Start it with
  `.\Start-Haru.ps1 -Device Vulkan0`, then press Check again."
- One **Check again** button at the bottom. It re-calls `/api/health`
  (and re-runs the on-demand probes). It does not restart anything.
- Never show raw JSON, stack traces, ports-as-proof ("port 8842 open"
  means nothing to the user — say "Voice engine is answering" instead).
- Keep the screen usable at phone width (about 375 px), light and dark
  mode, no console errors — same bar as CONTRIBUTING.md.

## Implementation checklist (for the integrator)

- [ ] Backend worker: implement `GET /api/health` per the contract
      above; add it to the gateway test suite (healthy engines → 200
      with `ok: true`; Ollama down → `ok: false`, `ollama: "down"`).
- [ ] Frontend worker: first-run screen + Settings → Check setup, five
      stages, red/amber/green states, `Check again` button.
- [ ] Wire stage 3 to a real call: the "I heard them" confirmation only
      appears after a call ends.
- [ ] If `/api/health` returns 404 (old gateway), show the "not
      available yet" message — never fake the checks.
- [ ] Manual test on Faiz's PC: stop Ollama → checklist goes red on the
      Ollama row with the right fix; stop Haru → red on the voice row;
      start both → green; make a real call → stage 3 confirms.
