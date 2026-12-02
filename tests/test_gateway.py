"""Gateway checks: the guard, the file allowlist, upload limits and chat history trimming.

Run with the project's Python:  .venv\\Scripts\\python.exe -m unittest tests.test_gateway -v
Needs no GPU, Ollama or Whisper: a fake Ollama records what the gateway would send.
"""
import asyncio
import importlib
import json
from pathlib import Path
import sys
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

HOST = {"Host": f"127.0.0.1:{server.PORT}"}
JSON = {**HOST, "Content-Type": "application/json"}
AUDIO = {**HOST, "Content-Type": "application/octet-stream"}


class Gateway(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        global server
        server = importlib.reload(server)  # a fresh app for every test
        self.sent = []
        self.stream_body = b'{"message":{"content":"Hello."},"done":true}\n'

        async def fake_chat(request):
            body = await request.json()
            self.sent.append(body)
            if body.get("stream"):
                return web.Response(body=self.stream_body, content_type="application/x-ndjson")
            return web.json_response({"message": {"content": "Hello."}, "done_reason": "load"})

        async def fake_version(request):
            return web.json_response({"version": "0.1.2-test"})

        async def fake_tags(request):
            return web.json_response({"models": [{"name": server.MODEL}]})

        fake = web.Application()
        fake.add_routes([web.post("/api/chat", fake_chat), web.get("/api/version", fake_version),
                         web.get("/api/tags", fake_tags)])
        self.ollama = TestServer(fake)
        await self.ollama.start_server()
        server.OLLAMA_URL = str(self.ollama.make_url("")).rstrip("/")
        self.client = TestClient(TestServer(server.app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        await self.ollama.close()

    async def status(self, method, path, headers=HOST, **kw):
        async with self.client.request(method, path, headers=headers, **kw) as r:
            return r.status

    async def test_unknown_host_is_refused(self):
        self.assertEqual(await self.status("GET", "/", headers={"Host": "evil.example:8843"}), 403)

    async def test_foreign_origin_is_refused(self):
        headers = {**JSON, "Origin": "https://evil.example"}
        self.assertEqual(await self.status("POST", "/api/chat", headers=headers, data="{}"), 403)

    async def test_wrong_content_type_is_refused(self):
        headers = {**HOST, "Content-Type": "text/plain"}
        self.assertEqual(await self.status("POST", "/api/chat", headers=headers, data="{}"), 415)

    async def test_only_allowlisted_files_are_served(self):
        for path in ("/", "/index.html", "/app.js", "/capture.js", "/manifest.json", "/sw.js",
                     "/media/agent-face.svg", "/media/icon-192.png", "/media/icon-512.png"):
            self.assertEqual(await self.status("GET", path), 200, path)
        for path in ("/server.py", "/README.md", "/tests/test_gateway.py", "/%2e%2e/server.py", "/.git/config"):
            self.assertEqual(await self.status("GET", path), 404, path)

    async def test_twenty_second_question_fits_and_longer_is_refused(self):
        rate = 48000
        async with self.client.post(f"/api/question-audio?rate={rate}", headers=AUDIO, data=bytes(rate * 2 * 20)) as r:
            # Silence gets past the size limit and is then rejected as "no signal", before Whisper.
            self.assertEqual(r.status, 400)
            self.assertIn("No microphone signal", await r.text())
        self.assertEqual(await self.status("POST", f"/api/question-audio?rate={rate}", headers=AUDIO,
                                           data=bytes(rate * 2 * 22)), 413)

    async def test_bad_sample_rate_is_refused(self):
        self.assertEqual(await self.status("POST", "/api/question-audio?rate=1", headers=AUDIO, data=bytes(100)), 400)

    async def test_long_history_is_trimmed_to_fit_the_window(self):
        history = [{"role": ("user", "assistant")[i % 2], "content": f"turn {i} " + "x" * 5990} for i in range(15)]
        history.append({"role": "user", "content": "latest question"})
        async with self.client.post("/api/chat", headers=JSON, json={"mode": "chat", "persona": "Max", "messages": history}) as r:
            self.assertEqual(r.status, 200)
        messages = self.sent[-1]["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[-1]["content"], "latest question")
        self.assertLessEqual(sum(len(m["content"]) for m in messages), 12000)
        self.assertTrue(messages[-2]["content"].startswith("turn 14"), "newest turns are kept first")

    async def test_malformed_chat_gets_400_not_a_crash(self):
        for body in ("not json", "[]", '{"mode": "chat"}', '{"mode": "chat", "messages": "hi"}',
                     '{"mode": "chat", "messages": [5, null]}', '{"mode": "chat", "messages": []}'):
            self.assertEqual(await self.status("POST", "/api/chat", headers=JSON, data=body), 400, body)
        self.assertEqual(await self.status("POST", "/api/debrief", headers=JSON, data="[]"), 400)

    async def test_security_headers_are_set(self):
        async with self.client.get("/", headers=HOST) as r:
            self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(r.headers["X-Frame-Options"], "DENY")

    async def test_garbled_call_message_does_not_end_the_call(self):
        async def fake_haru(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            async for msg in ws:  # echo everything back, like a voice engine answering
                await (ws.send_str(msg.data) if msg.type == 1 else ws.send_bytes(msg.data))
            return ws

        voice = web.Application()
        voice.add_routes([web.get("/v1/dialogue", fake_haru)])
        haru = TestServer(voice)
        await haru.start_server()
        server.VOICE_URL = str(haru.make_url("")).rstrip("/")
        try:
            async with self.client.ws_connect("/v1/dialogue?transcript=1", headers=HOST) as ws:
                await ws.send_str("this is not json")
                self.assertEqual((await ws.receive(timeout=5)).data, "this is not json")
                await ws.send_bytes(b"\x00\x00" * 64)
                self.assertEqual((await ws.receive(timeout=5)).data, b"\x00\x00" * 64)
        finally:
            await haru.close()

    async def test_warm_reports_success_and_caches_for_three_minutes(self):
        async with self.client.post("/api/warm", headers=JSON, json={}) as r:
            self.assertEqual(r.status, 200)
            body = await r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["detail"], "load")  # Ollama's done_reason for an empty-messages warm-up
        self.assertEqual(body["model"], server.MODEL)
        calls = len(self.sent)
        async with self.client.post("/api/warm", headers=JSON, json={}) as r:
            self.assertEqual(r.status, 200)
            self.assertTrue((await r.json())["ok"])
        self.assertEqual(len(self.sent), calls, "a second warm-up inside 180 s must not call Ollama again")

    async def test_warm_reports_a_dead_ollama_instead_of_silently_swallowing_it(self):
        async def failing_chat(request):
            return web.json_response({"error": "boom"}, status=500)

        failing = web.Application()
        failing.add_routes([web.post("/api/chat", failing_chat)])
        bad = TestServer(failing)
        await bad.start_server()
        server.OLLAMA_URL = str(bad.make_url("")).rstrip("/")
        try:
            async with self.client.post("/api/warm", headers=JSON, json={}) as r:
                self.assertEqual(r.status, 503)
                self.assertIn("Ollama", await r.text())
            # A failed warm-up must not count as warmed: the next call retries.
            self.assertEqual(await self.status("POST", "/api/warm", headers=JSON, data="{}"), 503)
        finally:
            await bad.close()

    async def test_health_reports_all_engines_when_they_are_up(self):
        async def fake_health(request):
            return web.Response(text="ok")  # Haru's /health is 200 with a plain body, not JSON

        haru_app = web.Application()
        haru_app.add_routes([web.get("/health", fake_health)])
        haru = TestServer(haru_app)
        await haru.start_server()
        server.VOICE_URL = str(haru.make_url("")).rstrip("/")
        try:
            async with self.client.get("/api/health", headers=HOST) as r:
                self.assertEqual(r.status, 200)
                body = await r.json()
        finally:
            await haru.close()
        self.assertTrue(body["ok"])
        self.assertEqual(body["gateway"], "ok")
        self.assertEqual(body["ollama"], "ok")
        self.assertEqual(body["haru"], "ok")
        self.assertEqual(body["voice"], "ok")
        self.assertEqual(body["whisper"], "not-loaded")
        self.assertEqual(body["textModel"], server.MODEL)
        self.assertEqual(body["voiceModel"], "haru-4b:q8_0")
        self.assertEqual(body["port"], server.PORT)
        self.assertGreaterEqual(body["uptimeSeconds"], 0)
        self.assertEqual(body["ollamaVersion"], "0.1.2-test")
        self.assertIn(server.MODEL, body["detail"]["ollama"])
        self.assertIn("not loaded yet", body["detail"]["whisper"])

    async def test_health_reports_wrong_model_when_ollama_is_up_but_the_model_is_not_pulled(self):
        async def fake_version(request):
            return web.json_response({"version": "0.1.2-test"})

        async def fake_tags(request):
            return web.json_response({"models": [{"name": "some-other-model:1b"}]})

        other = web.Application()
        other.add_routes([web.get("/api/version", fake_version), web.get("/api/tags", fake_tags)])
        ollama = TestServer(other)
        await ollama.start_server()
        server.OLLAMA_URL = str(ollama.make_url("")).rstrip("/")
        try:
            async with self.client.get("/api/health", headers=HOST) as r:
                self.assertEqual(r.status, 200)
                body = await r.json()
        finally:
            await ollama.close()
        self.assertFalse(body["ok"])
        self.assertEqual(body["ollama"], "wrong-model")
        self.assertIn(server.MODEL, body["detail"]["ollama"])

    async def test_health_still_answers_when_an_engine_is_down(self):
        server.OLLAMA_URL = "http://127.0.0.1:9"  # nothing listens here; refused at once
        server.VOICE_URL = "http://127.0.0.1:9"
        async with self.client.get("/api/health", headers=HOST) as r:
            self.assertEqual(r.status, 200)
            body = await r.json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["ollama"], "down")
        self.assertEqual(body["haru"], "down")
        self.assertEqual(body["whisper"], "not-loaded")  # health must not load the model to check it

    async def test_debrief_uses_the_interviewers_real_name(self):
        turns = [{"who": "liam", "text": "Tell me about a hard bug."},
                 {"who": "you", "text": "I traced it to a race condition."}]
        async with self.client.post("/api/debrief", headers=JSON,
                                    json={"brief": "Junior dev", "turns": turns,
                                          "interviewer": "liam"}) as r:
            self.assertEqual(r.status, 200)
        asked = self.sent[-1]["messages"][1]["content"]
        self.assertIn("Liam: Tell me about a hard bug.", asked)
        self.assertIn("Candidate: I traced it to a race condition.", asked)
        self.assertIn("Interviewer: Liam", asked)

    async def test_debrief_labels_old_max_turns_with_the_new_interviewer_name(self):
        # Saved interviews recorded the interviewer as "max"; they still count,
        # but the feedback now names whoever actually interviewed.
        turns = [{"who": "max", "text": "Why this job?"},
                 {"who": "you", "text": "I like building things."}]
        async with self.client.post("/api/debrief", headers=JSON,
                                    json={"brief": "Dev", "turns": turns,
                                          "interviewer": "sofia",
                                          "interviewer_name": "Sofia"}) as r:
            self.assertEqual(r.status, 200)
        asked = self.sent[-1]["messages"][1]["content"]
        self.assertIn("Sofia: Why this job?", asked)

    async def test_debrief_still_accepts_old_max_turns_with_no_interviewer(self):
        turns = [{"who": "max", "text": "Why this job?"},
                 {"who": "you", "text": "I like building things."}]
        async with self.client.post("/api/debrief", headers=JSON,
                                    json={"brief": "Dev", "turns": turns}) as r:
            self.assertEqual(r.status, 200)
        asked = self.sent[-1]["messages"][1]["content"]
        self.assertIn("Max: Why this job?", asked)

    async def test_chat_rate_limit_stops_a_runaway_client(self):
        body = {"mode": "chat", "messages": [{"role": "user", "content": "hi"}]}
        statuses, retry_after = [], None
        for _ in range(31):
            async with self.client.post("/api/chat", headers=JSON, json=body) as r:
                statuses.append(r.status)
                retry_after = r.headers.get("Retry-After")
        self.assertEqual(statuses[:30], [200] * 30)
        self.assertEqual(statuses[30], 429)
        self.assertEqual(retry_after, "60")

    async def test_stream_requires_a_completed_nonempty_reply(self):
        body = {"mode": "chat", "stream": True, "messages": [{"role": "user", "content": "Hello"}]}
        for wire, terminal in [
            (self.stream_body, {"done": True}),
            (b'{"message":{"content":"Half"}}\n', "error"),
            (b'{"error":"model stopped"}\n', "error"),
            (b'{"message":null}\n', "error"),
            (b'{"message":{"content":" "},"done":true}\n', "error"),
        ]:
            with self.subTest(wire=wire):
                self.stream_body = wire
                async with self.client.post("/api/chat", headers=JSON, json=body) as response:
                    self.assertEqual(response.content_type, "application/x-ndjson")
                    events = [json.loads(line) for line in (await response.text()).splitlines()]
                if terminal == "error":
                    self.assertIn("error", events[-1])
                    self.assertFalse(any(e.get("done") for e in events))
                else:
                    self.assertEqual(events, [{"text": "Hello."}, terminal])

    async def test_stop_before_first_token_closes_the_model_request(self):
        started, stopped = asyncio.Event(), asyncio.Event()

        async def slow_chat(request):
            await request.read()
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        fake = web.Application()
        fake.router.add_post("/api/chat", slow_chat)
        async with TestClient(TestServer(fake)) as engine:
            server.OLLAMA_URL = str(engine.make_url("")).rstrip("/")
            body = {"mode": "chat", "stream": True, "messages": [{"role": "user", "content": "Hi"}]}
            request = asyncio.create_task(self.client.post("/api/chat", headers=JSON, json=body))
            try:
                await asyncio.wait_for(started.wait(), 3)
            finally:
                request.cancel()
                await asyncio.gather(request, return_exceptions=True)
            await asyncio.wait_for(stopped.wait(), 3)

    async def test_local_addon_loads_only_when_configured(self):
        self.assertEqual((await (await self.client.get("/api/addons", headers=HOST)).json())["scripts"], [])
        self.assertEqual(await self.status("GET", "/addon.js"), 404)
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "addon.py").write_text(
                "from aiohttp import web\n"
                "async def hello(request):\n    return web.json_response({'addon': True})\n"
                "def setup(app, gateway):\n    app.router.add_get('/api/addon-hello', hello)\n")
            Path(folder, "addon.js").write_text("window.addonLoaded = true;")
            await self.client.close()
            server.ADDONS_DIR = folder
            fresh = server.web.Application(middlewares=[server.guard])
            fresh["warm_after"] = [0]
            fresh.cleanup_ctx.append(server.client)
            server.load_addon(fresh)
            fresh.router.add_get("/api/addons", server.addons)
            fresh.router.add_get("/{asset:.*}", server.asset)
            self.client = TestClient(TestServer(fresh))
            await self.client.start_server()
            self.assertEqual((await (await self.client.get("/api/addon-hello", headers=HOST)).json()), {"addon": True})
            self.assertEqual((await (await self.client.get("/api/addons", headers=HOST)).json())["scripts"], ["/addon.js"])
            self.assertEqual(await self.status("GET", "/addon.js"), 200)
            self.assertEqual(await self.status("GET", "/addon.py"), 404)

    async def test_short_history_is_sent_whole(self):
        history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}, {"role": "user", "content": "how are you?"}]
        async with self.client.post("/api/chat", headers=JSON, json={"mode": "chat", "persona": "Max", "messages": history}) as r:
            self.assertEqual(r.status, 200)
        self.assertEqual([m["content"] for m in self.sent[-1]["messages"][1:]], ["hi", "hello", "how are you?"])


if __name__ == "__main__":
    unittest.main()
