"""Gateway checks: the guard, the file allowlist, upload limits and chat history trimming.

Run with the project's Python:  .venv\\Scripts\\python.exe -m unittest tests.test_gateway -v
Needs no GPU, Ollama or Whisper: a fake Ollama records what the gateway would send.
"""
import importlib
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

        async def fake_chat(request):
            self.sent.append(await request.json())
            return web.json_response({"message": {"content": "Hello."}})

        fake = web.Application()
        fake.add_routes([web.post("/api/chat", fake_chat)])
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
        for path in ("/", "/index.html", "/app.js", "/capture.js", "/media/agent-face.svg"):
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

    async def test_short_history_is_sent_whole(self):
        history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}, {"role": "user", "content": "how are you?"}]
        async with self.client.post("/api/chat", headers=JSON, json={"mode": "chat", "persona": "Max", "messages": history}) as r:
            self.assertEqual(r.status, 200)
        self.assertEqual([m["content"] for m in self.sent[-1]["messages"][1:]], ["hi", "hello", "how are you?"])


if __name__ == "__main__":
    unittest.main()
