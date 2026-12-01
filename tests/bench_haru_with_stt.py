"""Haru step time alone vs while Whisper transcribes on the CPU (stage 3 check).

Talks to the already-running speech.cpp server on 127.0.0.1:8842 (start it with Start-Haru.ps1).
Sends the 8.4 s test question at real time, frame by frame, and times each reply frame.
Run:  .venv\\Scripts\\python.exe tests\\bench_haru_with_stt.py
"""
import asyncio
import json
import os
from pathlib import Path
import statistics
import sys
import threading
import time
import wave

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

WAV = Path(os.getenv("HARU_TEST_WAV", Path(__file__).resolve().parent / "question.wav"))
FRAME = 3200  # samples at 24 kHz = 133 ms


async def run(label, background=None):
    with wave.open(str(WAV)) as w:
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    frames = [pcm[i:i + FRAME * 2] for i in range(0, len(pcm), FRAME * 2)]
    frames = [f.ljust(FRAME * 2, b"\0") for f in frames] + [bytes(FRAME * 2)] * 8
    sent, got = [], []
    stop = threading.Event()
    worker = None
    if background:
        worker = threading.Thread(target=background, args=(stop,), daemon=True)
        worker.start()
    async with aiohttp.ClientSession() as http:
        # Haru holds one conversation at a time and needs a moment to release the last one.
        for attempt in range(20):
            try:
                ws_cm = await http.ws_connect("http://127.0.0.1:8842/v1/dialogue")
                break
            except aiohttp.WSServerHandshakeError as exc:
                if exc.status != 409 or attempt == 19:
                    raise
                await asyncio.sleep(0.5)
        async with ws_cm as ws:
            await ws.send_str(json.dumps({"type": "start", "sample_rate": rate, "name": "Haru",
                                          "language": "en", "max_seconds": 60}))
            while True:
                msg = await ws.receive(timeout=60)
                if msg.type == aiohttp.WSMsgType.TEXT and json.loads(msg.data).get("type") == "started":
                    break

            async def reader():
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.BINARY:
                        got.append(time.perf_counter())

            task = asyncio.create_task(reader())
            t0 = time.perf_counter()
            for i, frame in enumerate(frames):
                await asyncio.sleep(max(0, t0 + i * FRAME / rate - time.perf_counter()))
                sent.append(time.perf_counter())
                await ws.send_bytes(frame)
            await asyncio.sleep(1.5)
            task.cancel()
    stop.set()
    if worker:
        worker.join(5)
    # Haru streams its frames at its own steady pace. What matters is whether it keeps a
    # 133 ms beat: gaps between its frames, and how far behind that beat the last frame falls.
    gaps = sorted((b - a) * 1000 for a, b in zip(got, got[1:]))
    if not gaps:
        print(f"{label:<28} no audio frames received from Haru (is it running and answering?)")
        return gaps
    behind = max(0.0, (got[-1] - got[0] - (len(got) - 1) * FRAME / rate) * 1000) if len(got) > 1 else 0.0
    p = lambda q: gaps[min(len(gaps) - 1, int(q * len(gaps)))]
    print(f"{label:<28} frames {len(got):3d}  gap median {statistics.median(gaps):6.1f} ms  "
          f"p95 {p(0.95):6.1f} ms  max {gaps[-1]:6.1f} ms  behind the beat {behind:5.0f} ms")
    return gaps


def whisper_load(stop):
    with wave.open(str(WAV)) as w:
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    while not stop.is_set():
        server.transcribe(pcm, rate)


async def main():
    server.stt_model()
    await run("Haru alone (warm-up)")
    base = await run("Haru alone")
    busy = await run("Haru + Whisper on the CPU", whisper_load)
    if not base or not busy:
        return
    print(f"change in p95 gap: {busy[int(0.95 * len(busy))] - base[int(0.95 * len(base))]:+.1f} ms "
          "(a frame is 133 ms; gaps well over 133 ms would be audible stutter)")


if __name__ == "__main__":
    asyncio.run(main())
