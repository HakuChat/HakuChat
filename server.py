import asyncio
import importlib.util
import json
import os
import sys
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, web

ROOT = Path(__file__).resolve().parent
STARTED = time.monotonic()  # gateway uptime for /api/health
# Set HARU_SEGMENT_LOG=1 to log AnswerSegmenter boundaries to stderr (see the class below).
SEGMENT_LOG = os.getenv("HARU_SEGMENT_LOG") == "1"
MODEL = os.getenv("HARU_TEXT_MODEL", "lfm3:1.7b-q4_K_M")
VOICE_MODEL = os.getenv("HARU_MODEL", "haru-4b:q8_0")  # same default as Start-Haru.ps1 / start.sh
DEBRIEF_MODEL = os.getenv("HARU_DEBRIEF_MODEL", MODEL)
# The address your phone opens, e.g. "my-pc.tailnet-name.ts.net:8844". Empty = this PC only.
def saved_phone_host():
    """.haru/phone-host.txt, so the address survives restarts from a new terminal."""
    try:
        raw = (ROOT / ".haru" / "phone-host.txt").read_bytes()
    except OSError:
        return ""
    # Windows PowerShell 5 writes UTF-16 with a byte-order mark; everything else writes UTF-8.
    return raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig").strip()


PHONE = os.getenv("HARU_PHONE_HOST") or saved_phone_host()
PORT = int(os.getenv("HARU_PORT", "8843"))
# Calls are capped at 600 s by Haru; the gateway closes any call still open 10 s after that.
CALL_LIMIT_SECONDS = 610
# Whisper model for the opt-in interview transcript and clear questions (CPU, int8).
# A size name ("base.en") downloads once from Hugging Face; a folder path uses a local copy.
STT_MODEL = os.getenv("HARU_STT_MODEL", "base.en")
# Where the two engines listen. Both should stay on this PC (loopback).
OLLAMA_URL = os.getenv("HARU_OLLAMA_URL", "http://127.0.0.1:11434")
VOICE_URL = os.getenv("HARU_VOICE_URL", "http://127.0.0.1:8842")


# Cheap per-IP throttle (single-user gateway; Tailscale Serve proxies everything
# through 127.0.0.1, so in practice this is one shared bucket — which is the
# intended effect here). Limits are deliberately generous: a person tapping the
# phone cannot hit 30 chats a minute by accident, and 10 call starts a minute
# covers the client's one retry. Health is never throttled: it is the diagnostic
# you reach for when something else looks stuck.
_RATE_WINDOW = 60.0
_RATE_LIMITS = {"/api/chat": 30, "/v1/dialogue": 10}
_RATE_BUCKETS = {}  # (remote, path) -> deque of monotonic timestamps, in memory only


def _rate_limited(request, path):
    now = time.monotonic()
    bucket = _RATE_BUCKETS.setdefault((request.remote or "?", path), deque())
    while bucket and bucket[0] <= now - _RATE_WINDOW:
        bucket.popleft()
    if len(bucket) >= _RATE_LIMITS[path]:
        return True
    bucket.append(now)
    return False


@web.middleware
async def guard(request, handler):
    if request.host not in {PHONE, f"127.0.0.1:{PORT}", f"localhost:{PORT}"} - {""}:
        print(f"Refused a request for {request.host!r}. If that is your phone's address, "
              "put it in .haru/phone-host.txt (see README) and restart.", file=sys.stderr, flush=True)
        raise web.HTTPForbidden(text="This address is not set up. See the PC's .haru/app.log.")
    if request.path in _RATE_LIMITS and _rate_limited(request, request.path):
        raise web.HTTPTooManyRequests(text="Too many requests. Wait a minute and try again.",
                                      headers={"Retry-After": "60"})
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        raise web.HTTPForbidden()
    expected_type = "application/octet-stream" if request.path == "/api/question-audio" else "application/json"
    if request.method == "POST" and request.content_type != expected_type:
        raise web.HTTPUnsupportedMediaType()
    response = await handler(request)
    # API and call traffic is never stored. App files may be kept for offline
    # use, but "no-cache" makes the phone check for a newer copy every time
    # (a cheap 304 when nothing changed), so a fix on the PC reaches the phone
    # on the next load instead of up to an hour later.
    if request.path in {"/", "/index.html", "/studio.css", "/studio.js", "/app.js", "/capture.js", "/mascot.js",
                        "/manifest.json", "/sw.js"} or request.path.startswith("/media/"):
        response.headers["Cache-Control"] = "no-cache"
    else:
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def warm_chat(request):
    # Start loading while the user reads the screen or types the first message.
    # An empty message list is a real warm-up, not a no-op: Ollama answers it with
    # 200 and done_reason "load", which loads the model into memory. The result is
    # reported back instead of swallowed, so a dead Ollama shows up here (and in
    # /api/health) instead of surfacing later as a slow first chat. The client
    # ignores the body and any error, so this stays compatible with app.js.
    now = time.monotonic()
    if now < request.app["warm_after"][0]:
        return web.json_response({"ok": True, "detail": "already warm", "model": MODEL})
    request.app["warm_after"][0] = now + 180
    try:
        async with request.app["client"].post(OLLAMA_URL + "/api/chat", json={
            "model": MODEL, "messages": [], "stream": False, "keep_alive": "10m",
            "options": {"num_ctx": 4096}
        }) as response:
            response.raise_for_status()
            try:
                detail = (await response.json()).get("done_reason") or "loaded"
            except Exception:  # a 200 with an unparseable body still warmed the model
                detail = "loaded"
    except (ClientError, TimeoutError):
        request.app["warm_after"][0] = 0  # let the next warm-up retry straight away
        raise web.HTTPServiceUnavailable(text="Ollama did not answer the warm-up request. "
                                              "Check Ollama on the PC and retry.")
    return web.json_response({"ok": True, "detail": detail, "model": MODEL})


async def _get_json(session, url):
    """GET a local engine URL: (HTTP status or None, parsed JSON or None). Fast; never raises."""
    try:
        async with session.get(url, timeout=ClientTimeout(total=1, sock_connect=1)) as response:
            try:
                return response.status, await response.json()
            except Exception:  # e.g. Haru's /health answers 200 with an empty/plain body
                return response.status, None
    except (ClientError, TimeoutError):
        return None, None


async def _ollama_status(session):
    """Ollama state for /api/health: ("ok" / "down" / "wrong-model", version, short detail)."""
    status, body = await _get_json(session, OLLAMA_URL + "/api/version")
    if status != 200:
        return "down", None, "Ollama is not answering"
    version = (body or {}).get("version")
    # Ollama is up: is the configured text model actually pulled?
    status, body = await _get_json(session, OLLAMA_URL + "/api/tags")
    if status == 200 and body is not None:
        names = [m.get("name") for m in body.get("models", []) if isinstance(m, dict)]
        if MODEL not in names:
            return "wrong-model", version, f"Ollama is up but model {MODEL} is not pulled yet"
    # "available" = pulled and ready to load; whether it sits in memory right now is not checked.
    available = f"Ollama {version} up, model {MODEL} available" if version else f"Ollama up, model {MODEL} available"
    return "ok", version, available


async def _haru_status(session):
    status, _ = await _get_json(session, VOICE_URL + "/health")
    if status == 200:
        return "ok", "Voice engine is answering"
    return "down", "Voice engine is not answering"


async def health(request):
    """Fast liveness summary, per docs/SETUP-CHECKLIST.md: flat status strings the
    checklist UI reads, plus the detail this task asked for (version, port, uptime).
    Reads only, downloads nothing, never loads Whisper and never starts an engine:
    the Whisper entry just says whether the model is already in memory. "busy"
    (Haru already in a call) is not reported here — /health cannot see it, and a
    WebSocket probe would disturb the single-call slot; the client already reports
    a 409 on call start as "already on another call"."""
    session = request.app["client"]
    (ollama, ollama_version, ollama_detail), (haru, haru_detail) = await asyncio.gather(
        _ollama_status(session), _haru_status(session))
    if _stt is not None:
        whisper, whisper_detail = "ready", f"{STT_MODEL} loaded"
    elif _STT_ERROR:
        whisper, whisper_detail = "down", "Whisper failed to load"
    else:
        whisper, whisper_detail = "not-loaded", f"{STT_MODEL} not loaded yet — loads on first use"
    return web.json_response({
        "ok": ollama == "ok" and haru == "ok",
        "gateway": "ok",
        "ollama": ollama,
        "haru": haru,
        "voice": haru,  # same engine; "voice" is the name the start scripts use
        "whisper": whisper,
        "textModel": MODEL,
        "voiceModel": VOICE_MODEL,
        "port": PORT,
        "uptimeSeconds": round(time.monotonic() - STARTED, 1),
        "ollamaVersion": ollama_version,
        "detail": {"ollama": ollama_detail, "haru": haru_detail, "whisper": whisper_detail},
    })


async def read_json(request):
    """The request body as a JSON object, or a plain 400 instead of a crash."""
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="Send a JSON object.")
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="Send a JSON object.")
    return data


async def chat(request):
    data = await read_json(request)
    if not isinstance(data.get("messages"), list):
        raise web.HTTPBadRequest(text="Send a list of messages.")
    mode = data.get("mode")
    if mode not in ("work", "chat"):
        raise web.HTTPBadRequest()
    system = {
        "work": "Help with work. Base answers on the supplied information. Flag assumptions and ask for missing context.",
        "chat": "Hold a friendly conversation in character.",
    }[mode]
    persona = str(data.get("persona", ""))[:700]
    if mode == "work" and data.get("brief"):
        system += "\nUser-supplied project brief:\n" + str(data["brief"])[:4000]
    messages = [{"role": "system", "content": system + "\n" + persona}]
    # Keep the newest turns that fit: about 4 characters a token, leaving room for the
    # 512-token reply in the 4,096-token window. Otherwise Ollama silently drops the start.
    budget, history = max(12000 - len(messages[0]["content"]), 2000), []
    for item in reversed(data["messages"][-16:]):
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            continue
        if not isinstance(item.get("content"), str) or not item["content"].strip():
            raise web.HTTPBadRequest(text="Each message needs text.")
        content = item["content"][:6000]
        if history and len(content) > budget:
            break
        content = content[:budget]
        history.append({"role": item["role"], "content": content})
        budget -= len(content)
    messages += reversed(history)
    if messages[-1]["role"] != "user":
        raise web.HTTPBadRequest()
    progressive = data.get("stream") is True
    output = None
    try:
        async with request.app["client"].post(OLLAMA_URL + "/api/chat", json={
            "model": MODEL, "messages": messages, "stream": progressive, "think": False, "keep_alive": "10m",
            "options": {"num_ctx": 4096, "num_predict": 512}
        }) as response:
            response.raise_for_status()
            if progressive:
                output = web.StreamResponse(headers={"Content-Type":"application/x-ndjson", "Cache-Control":"no-store"})
                await output.prepare(request)
                delivered = False
                async for line in response.content:
                    event = json.loads(line)
                    if not isinstance(event, dict) or event.get("error"):
                        raise ValueError("Generation failed")
                    message = event.get("message", {})
                    if not isinstance(message, dict) or not isinstance(message.get("content", ""), str):
                        raise ValueError("Invalid reply")
                    delta = message.get("content", "")
                    if delta:
                        delivered |= bool(delta.strip())
                        await output.write((json.dumps({"text":delta}) + "\n").encode())
                    if event.get("done") and delivered:
                        await output.write(b'{"done":true}\n')
                        return output
                raise ValueError("Incomplete generation")
            reply = (await response.json())["message"]["content"].strip()
            if not reply:
                raise ValueError()
    except (ClientError, ConnectionResetError, TimeoutError, ValueError, KeyError):
        if output is not None and output.prepared:
            try:
                await output.write(b'{"error":"Reply interrupted. Please retry."}\n')
            except ConnectionResetError:
                pass  # The phone left mid-reply (app closed, screen locked, signal lost); nobody to tell.
            return output
        raise web.HTTPServiceUnavailable(text="Local chat is unavailable. Check Ollama on the PC and retry.")
    return web.json_response({"reply": reply})


_stt = None
_STT_ERROR = False  # a load was attempted and failed; /api/health reports whisper "down"


def stt_model():
    """Load Whisper once. The first run downloads the model (about 140 MB); after that it is local."""
    global _stt, _STT_ERROR
    if _stt is None:
        from faster_whisper import WhisperModel
        try:
            _stt = WhisperModel(STT_MODEL, device="cpu", compute_type="int8")
        except Exception:
            _STT_ERROR = True
            raise
        _STT_ERROR = False
    return _stt


def transcribe(pcm16: bytes, rate: int) -> str:
    """Mono int16 PCM at `rate` -> text. CPU only, so Haru keeps the graphics card."""
    import numpy as np
    audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    if rate != 16000 and len(audio):
        n = int(len(audio) * 16000 / rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
    segments, _ = stt_model().transcribe(audio, language="en", beam_size=1, vad_filter=False)
    return " ".join(s.text.strip() for s in segments).strip()


async def question_audio(request):
    """Transcribe one explicitly recorded question, in memory only."""
    try:
        rate = int(request.query.get("rate", ""))
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid sample rate.")
    if not 8000 <= rate <= 96000:
        raise web.HTTPBadRequest(text="Unsupported microphone sample rate.")
    limit = rate * 2 * 21
    recording = bytearray()
    async for chunk in request.content.iter_chunked(16384):
        if len(recording) + len(chunk) > limit:
            raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=len(recording)+len(chunk))
        recording.extend(chunk)
    if len(recording) < rate // 2 or len(recording) % 2:
        raise web.HTTPBadRequest(text="Record a complete question and try again.")
    import numpy as np
    if np.abs(np.frombuffer(recording, dtype=np.int16).astype(np.int32)).max() < 100:
        raise web.HTTPBadRequest(text="No microphone signal. Unmute and try again.")
    try:
        words = await asyncio.to_thread(transcribe, bytes(recording), rate)
    except Exception:
        raise web.HTTPServiceUnavailable(text="The local transcription engine is unavailable.")
    if not words:
        raise web.HTTPBadRequest(text="No words heard. Try speaking closer to the microphone.")
    return web.json_response({"text": words})


class AnswerSegmenter:
    """Cuts the caller's microphone stream into answers at pauses (simple loudness gate).

    An answer ends after `pause` seconds of quiet following at least `min_speech` seconds of speech.
    Audio stays in memory only and is dropped once transcribed.

    Tuning (defaults: RMS threshold 600, pause 0.9 s, min_speech 0.6 s, max_len 45 s):
    - threshold (RMS 600 on int16 samples, full scale ~32768): raise it if room noise or
      breathing keeps starting answers; lower it if a quiet speaker is missed. The unit
      tests use a constant tone at amplitude 8192 (RMS ~8192), far above the gate, so they
      say nothing about real speech levels — validate any change against a real interview.
    - pause (0.9 s): longer merges answers across thoughtful pauses but delays the
      transcript; shorter splits mid-sentence when the speaker hesitates. If answers are
      split mid-sentence, try 1.2-1.5 s; if two answers merge into one, try 0.6 s.
    - min_speech (0.6 s): anything shorter is discarded as a cough or mic bump. Lower it
      only if genuine one-word answers ("Yes.") are being dropped.
    - max_len (45 s): safety valve — a long unbroken answer is cut here even without a
      pause, so a transcript never waits forever. Lower it (e.g. 20 s) if transcripts
      feel late on long answers.
    To check a real interview, run the gateway once with HARU_SEGMENT_LOG=1: each segment
    boundary is printed to stderr (speech seconds, trailing quiet, buffered length) and
    nothing is written to disk. Turn it off afterwards.
    """

    def __init__(self, rate, threshold=600, pause=0.9, min_speech=0.6, max_len=45.0):
        self.rate, self.threshold = rate, threshold
        self.pause, self.min_speech, self.max_len = pause, min_speech, max_len
        self.buf, self.speech, self.quiet = bytearray(), 0.0, 0.0

    def feed(self, chunk: bytes):
        """Returns a finished answer's PCM bytes, or None."""
        import numpy as np
        samples = np.frombuffer(chunk, dtype=np.int16)
        if not len(samples):
            return None
        seconds = len(samples) / self.rate
        loud = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) > self.threshold
        if loud:
            self.speech += seconds
            self.quiet = 0.0
            self.buf += chunk
        elif self.buf:
            self.quiet += seconds
            self.buf += chunk
        too_long = len(self.buf) / 2 / self.rate >= self.max_len
        if self.buf and (self.quiet >= self.pause or too_long):
            return self.finish()
        return None

    def finish(self):
        done = bytes(self.buf) if self.speech >= self.min_speech else None
        if SEGMENT_LOG and self.buf:
            buffered = len(self.buf) / 2 / self.rate
            if done:
                print(f"[segment] answer: {self.speech:.2f}s speech, {self.quiet:.2f}s trailing quiet, "
                      f"{buffered:.2f}s buffered", file=sys.stderr, flush=True)
            else:
                print(f"[segment] dropped {self.speech:.2f}s of speech "
                      f"(under min_speech {self.min_speech}s)", file=sys.stderr, flush=True)
        self.buf, self.speech, self.quiet = bytearray(), 0.0, 0.0
        return done


async def dialogue(request):
    # Opt-in only (interview rehearsal): write down the caller's answers on this PC.
    # Ordinary calls never set this, and nothing is ever saved to disk.
    want_transcript = request.query.get("transcript") == "1"
    try:
        upstream = await request.app["client"].ws_connect(VOICE_URL + "/v1/dialogue")
    except (ClientError, TimeoutError) as exc:
        # A browser cannot read the status of a refused WebSocket, so accept the phone's
        # socket and say plainly why the call cannot start, then close it.
        busy = getattr(exc, "status", None) == 409
        reason = ("Haru is already on another call. End it, then try again." if busy
                  else "Haru's voice engine is not running on the PC. Run Start-Haru.ps1.")
        phone = web.WebSocketResponse()
        await phone.prepare(request)
        await phone.send_str(json.dumps({"type": "error", "error": {"message": reason}}))
        await phone.close()
        return phone
    async with upstream:
        phone = web.WebSocketResponse(max_msg_size=256*1024)
        await phone.prepare(request)
        segmenter = None
        pending = set()
        transcript_finished = False

        async def write_down(pcm, rate):
            try:
                text = await asyncio.get_running_loop().run_in_executor(None, transcribe, pcm, rate)
            except Exception as exc:  # a failed transcript must never end the call
                text = ""
                if not phone.closed:
                    await phone.send_str(json.dumps({"type": "you_said_error", "message": type(exc).__name__}))
            if text and not phone.closed:
                await phone.send_str(json.dumps({"type": "you_said", "text": text}))

        async def finish_transcript():
            nonlocal transcript_finished
            if transcript_finished:
                return
            transcript_finished = True
            if pending:
                await asyncio.gather(*tuple(pending), return_exceptions=True)
            last = segmenter.finish() if segmenter else None
            if last:
                await write_down(last, segmenter.rate)

        async def relay(source, dest, from_phone):
            nonlocal segmenter
            async for msg in source:
                if msg.type == WSMsgType.TEXT:
                    if want_transcript:
                        try:
                            event_type = json.loads(msg.data).get("type")
                        except (ValueError, AttributeError):
                            event_type = None  # one malformed frame must not end the call
                        if from_phone and event_type == "finish_transcript":
                            await finish_transcript()
                            await phone.send_json({"type":"transcript_done"})
                            continue
                        if not from_phone and event_type in ("end", "error"):
                            await finish_transcript()
                    if from_phone and want_transcript and segmenter is None:
                        try:
                            start = json.loads(msg.data)
                            if start.get("type") == "start":
                                segmenter = AnswerSegmenter(int(start.get("sample_rate") or 48000))
                        except (ValueError, TypeError, AttributeError):
                            pass
                    await dest.send_str(msg.data)
                elif msg.type == WSMsgType.BINARY:
                    await dest.send_bytes(msg.data)
                    if from_phone:  # how much of the phone's audio the noise/echo guard let through
                        heard[0] += 1
                        heard[1] += msg.data.count(0) != len(msg.data)
                    if from_phone and segmenter is not None and not transcript_finished:
                        answer = segmenter.feed(msg.data)
                        if answer:
                            task = asyncio.create_task(write_down(answer, segmenter.rate))
                            pending.add(task)
                            task.add_done_callback(pending.discard)
                else:
                    break

        heard = [0, 0]  # phone audio chunks: all, and those with sound (the rest were silenced on the phone)
        started = time.monotonic()
        tasks = [asyncio.create_task(relay(phone, upstream, True)), asyncio.create_task(relay(upstream, phone, False))]
        try:
            # Haru ends calls at 600 s itself; this backstop holds even if a future engine does not.
            await asyncio.wait(tasks, timeout=CALL_LIMIT_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await phone.close()
            if heard[0]:
                print(f"[call] {time.monotonic() - started:.0f} s; Haru heard the phone in {100 * heard[1] / heard[0]:.0f}% "
                      f"of {heard[0]} audio chunks (the rest were silenced by the noise and echo guard)",
                      file=sys.stderr, flush=True)
        return phone


DEBRIEF_SYSTEM = (
    "You are an interview coach. You get the job brief and the transcript of a practice interview. "
    "Write plain text, under 160 words, with exactly three short parts:\n"
    "What worked: quote one phrase the candidate actually said (in quotation marks) and say why it worked.\n"
    "One improvement: one specific, practical change.\n"
    "Practise next: one follow-up question the interviewer could ask.\n"
    "Use only what is in the transcript. Never invent answers the candidate did not give."
)


async def debrief(request):
    data = await read_json(request)
    # Who asked the questions: the client sends the chosen interviewer as an id
    # ("liam"), a display name ("Liam"), or {"id": ..., "name": ...}; an explicit
    # "interviewer_name" wins for display. Old turns recorded the interviewer as
    # "max" (app.js hard-coded it), so "max" still counts as the interviewer even
    # when a different interviewer is named — saved interviews keep working.
    raw = data.get("interviewer")
    if isinstance(raw, dict):
        interviewer_id = str(raw.get("id") or raw.get("name") or "max").strip().lower()
        interviewer_name = str(raw.get("name") or raw.get("id") or "Max").strip()
    elif isinstance(raw, str) and raw.strip():
        interviewer_id = raw.strip().lower()
        interviewer_name = raw.strip()
    else:
        interviewer_id, interviewer_name = "max", "Max"
    if isinstance(data.get("interviewer_name"), str) and data["interviewer_name"].strip():
        interviewer_name = data["interviewer_name"].strip()
    elif interviewer_name == interviewer_name.lower():
        interviewer_name = interviewer_name.title()
    interviewer_who = {interviewer_id, "max"}
    turns = [t for t in data.get("turns", []) if isinstance(t, dict)
             and str(t.get("who", "")).lower() in interviewer_who | {"you"}][-40:]
    answers = [str(t.get("text", "")).strip() for t in turns if str(t.get("who", "")).lower() == "you"]
    if not any(answers):
        raise web.HTTPBadRequest(text="No answers were written down. Turn on 'write down my answers' and try again.")
    brief = str(data.get("brief", ""))[:2000] or "(no brief given)"
    transcript = "\n".join((f"{interviewer_name}: " if str(t.get("who", "")).lower() in interviewer_who else "Candidate: ")
                           + str(t.get("text", ""))[:1200] for t in turns)
    messages = [{"role": "system", "content": DEBRIEF_SYSTEM},
                {"role": "user", "content": f"Job brief:\n{brief}\n\nInterviewer: {interviewer_name}\n\n"
                                            f"Transcript:\n{transcript[:8000]}"}]
    try:
        async with request.app["client"].post(OLLAMA_URL + "/api/chat", json={
            "model": DEBRIEF_MODEL, "messages": messages, "stream": False, "think": False,
            "options": {"num_ctx": 8192, "num_predict": 400, "temperature": 0.3}
        }) as response:
            response.raise_for_status()
            text = (await response.json())["message"]["content"].strip()
            if not text:
                raise ValueError()
    except (ClientError, TimeoutError, ValueError, KeyError):
        raise web.HTTPServiceUnavailable(text="Local feedback model is unavailable. Check Ollama on the PC and retry.")
    return web.json_response({"debrief": text})


# Optional local add-on, kept outside this repo: a folder (HARU_ADDONS_DIR) with addon.py, whose
# setup(app, gateway) may add routes, and addon.js, which the page loads. Nothing loads when unset.
ADDONS_DIR = os.getenv("HARU_ADDONS_DIR", "")
ADDON_JS = None


def load_addon(app):
    global ADDON_JS
    if not ADDONS_DIR:
        return
    folder = Path(ADDONS_DIR)
    if (folder / "addon.py").is_file():
        spec = importlib.util.spec_from_file_location("haku_local_addon", folder / "addon.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.setup(app, sys.modules[__name__])
    ADDON_JS = folder / "addon.js" if (folder / "addon.js").is_file() else None


async def addons(request):
    return web.json_response({"scripts": ["/addon.js"] if ADDON_JS else []})


async def asset(request):
    name = request.path.strip("/") or "index.html"
    if name == "addon.js" and ADDON_JS:
        return web.FileResponse(ADDON_JS)
    if name not in {"index.html", "studio.css", "studio.js", "app.js", "capture.js", "mascot.js", "manifest.json", "sw.js",
                    "media/agent-face.svg", "media/agent-mouth.svg", "media/icon.svg",
                    "media/icon-192.png", "media/icon-512.png", "media/haku-still.webp", "media/haku-wave.mp4"}:
        raise web.HTTPNotFound()
    return web.FileResponse(ROOT / name)


async def client(app):
    async with ClientSession(timeout=ClientTimeout(total=120, sock_connect=5)) as session:
        app["client"] = session
        yield


app = web.Application(middlewares=[guard], client_max_size=128*1024)
app["warm_after"] = [0]
app.cleanup_ctx.append(client)
app.add_routes([web.post("/api/chat", chat), web.post("/api/question-audio", question_audio), web.post("/api/warm", warm_chat), web.post("/api/debrief", debrief),
                web.get("/api/health", health), web.get("/api/addons", addons), web.get("/v1/dialogue", dialogue)])
load_addon(app)  # before the catch-all file route, so add-on routes are reachable
app.router.add_get("/{asset:.*}", asset)
if __name__ == "__main__":
    if not PHONE:
        print("No phone address set: only this PC can open the app. See README step 4.", file=sys.stderr, flush=True)
    for name, url in (("HARU_OLLAMA_URL", OLLAMA_URL), ("HARU_VOICE_URL", VOICE_URL)):
        if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
            print(f"Warning: {name} points off this PC ({url}). Chat or call audio will be sent there.",
                  file=sys.stderr, flush=True)
    # Lets the start scripts restart this gateway without touching any other program.
    (ROOT / ".haru").mkdir(exist_ok=True)
    (ROOT / ".haru" / "app.pid").write_text(str(os.getpid()))
    # Closing a phone request also closes its upstream Ollama stream, even before the first token.
    web.run_app(app, host="127.0.0.1", port=PORT, access_log=None, handler_cancellation=True)
