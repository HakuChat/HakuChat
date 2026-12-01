import asyncio
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, web

ROOT = Path(__file__).resolve().parent
MODEL = os.getenv("HARU_TEXT_MODEL", "lfm3:1.7b-q4_K_M")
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


@web.middleware
async def guard(request, handler):
    if request.host not in {PHONE, f"127.0.0.1:{PORT}", f"localhost:{PORT}"} - {""}:
        print(f"Refused a request for {request.host!r}. If that is your phone's address, "
              "put it in .haru/phone-host.txt (see README) and restart.", file=sys.stderr, flush=True)
        raise web.HTTPForbidden(text="This address is not set up. See the PC's .haru/app.log.")
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        raise web.HTTPForbidden()
    expected_type = "application/octet-stream" if request.path == "/api/question-audio" else "application/json"
    if request.method == "POST" and request.content_type != expected_type:
        raise web.HTTPUnsupportedMediaType()
    response = await handler(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def warm_chat(request):
    # Start loading while the user reads the screen or types the first message.
    now = time.monotonic()
    if now >= request.app["warm_after"][0]:
        request.app["warm_after"][0] = now + 180
        try:
            async with request.app["client"].post(OLLAMA_URL + "/api/chat", json={
                "model": MODEL, "messages": [], "stream": False, "keep_alive": "10m",
                "options": {"num_ctx": 4096}
            }) as response:
                response.raise_for_status()
        except (ClientError, TimeoutError):
            request.app["warm_after"][0] = 0
            raise web.HTTPServiceUnavailable()
    return web.json_response({})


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
        content = str(item["content"])[:6000]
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
                    delta = event.get("message", {}).get("content", "")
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
    except (ClientError, TimeoutError, ValueError, KeyError):
        if output is not None and output.prepared:
            try:
                await output.write(b'{"error":"Reply interrupted. Please retry."}\n')
            except ConnectionResetError:
                pass  # The phone left mid-reply (app closed, screen locked, signal lost); nobody to tell.
            return output
        raise web.HTTPServiceUnavailable(text="Local chat is unavailable. Check Ollama on the PC and retry.")
    return web.json_response({"reply": reply})


_stt = None


def stt_model():
    """Load Whisper once. The first run downloads the model (about 140 MB); after that it is local."""
    global _stt
    if _stt is None:
        from faster_whisper import WhisperModel
        _stt = WhisperModel(STT_MODEL, device="cpu", compute_type="int8")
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
                    if from_phone and segmenter is not None and not transcript_finished:
                        answer = segmenter.feed(msg.data)
                        if answer:
                            task = asyncio.create_task(write_down(answer, segmenter.rate))
                            pending.add(task)
                            task.add_done_callback(pending.discard)
                else:
                    break

        tasks = [asyncio.create_task(relay(phone, upstream, True)), asyncio.create_task(relay(upstream, phone, False))]
        try:
            # Haru ends calls at 600 s itself; this backstop holds even if a future engine does not.
            await asyncio.wait(tasks, timeout=CALL_LIMIT_SECONDS, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await phone.close()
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
    turns = [t for t in data.get("turns", []) if isinstance(t, dict) and t.get("who") in ("max", "you")][-40:]
    answers = [str(t.get("text", "")).strip() for t in turns if t["who"] == "you"]
    if not any(answers):
        raise web.HTTPBadRequest(text="No answers were written down. Turn on 'write down my answers' and try again.")
    brief = str(data.get("brief", ""))[:2000] or "(no brief given)"
    transcript = "\n".join(("Interviewer: " if t["who"] == "max" else "Candidate: ") + str(t.get("text", ""))[:1200]
                           for t in turns)
    messages = [{"role": "system", "content": DEBRIEF_SYSTEM},
                {"role": "user", "content": "Job brief:\n" + brief + "\n\nTranscript:\n" + transcript[:8000]}]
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


async def asset(request):
    name = request.path.strip("/") or "index.html"
    if name not in {"index.html", "app.js", "capture.js", "mascot.js", "media/agent-face.svg", "media/agent-mouth.svg"}:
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
                web.get("/v1/dialogue", dialogue), web.get("/{asset:.*}", asset)])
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
    web.run_app(app, host="127.0.0.1", port=PORT, access_log=None)
