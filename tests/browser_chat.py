"""Optional browser regression check. Install Playwright and Chromium, then run
python tests/browser_chat.py [path-to-chromium]. Uses local test engines only.
"""
import asyncio
from pathlib import Path
import sys

from aiohttp import web
from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


async def main():
    requests = []
    generation = asyncio.Event()
    interrupt = asyncio.Event()

    async def model(request):
        body = await request.json()
        if not body.get("stream"):
            return web.json_response({"done": True, "done_reason": "load"})
        requests.append(body)
        response = web.StreamResponse()
        await response.prepare(request)
        await response.write(b'{"message":{"content":"First"}}\n')
        if body["messages"][-1]["content"] == "Interrupted in Work" and not interrupt.is_set():
            await interrupt.wait()
            return response  # The model disappeared before its terminal event.
        await generation.wait()
        await response.write(b'{"message":{"content":" reply."},"done":true}\n')
        return response

    fake = web.Application()
    fake.router.add_post("/api/chat", model)
    async with TestServer(fake) as engine, TestServer(server.app) as gateway, async_playwright() as pw:
        server.OLLAMA_URL = str(engine.make_url("")).rstrip("/")
        server.PORT = gateway.port
        browser = await pw.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
        try:
            context = await browser.new_context(viewport={"width": 375, "height": 740}, color_scheme="light", reduced_motion="reduce")
            page = await context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(str(gateway.make_url("/")))
            message = page.get_by_role("textbox", name="Message", exact=True)
            switcher = page.get_by_role("button", name="Conversations", exact=True)

            async def switch(name):
                await switcher.click()
                await page.get_by_role("searchbox").fill(name)
                await page.locator(".thread-row").first.click()

            film = page.locator("#mascotFilm")
            assert await film.get_attribute("src") is None
            await page.get_by_role("button", name="Play mascot animation").click()
            await page.wait_for_function("document.querySelector('video').currentTime > 0.1")
            await page.get_by_role("button", name="Pause mascot animation").click()
            await page.reload()
            await expect(page.get_by_role("button", name="Play mascot animation")).to_be_visible()
            assert await film.evaluate("(video) => video.paused")
            await message.fill("Remember this question")
            await message.press("Enter")
            await expect(page.locator(".msg.them").last).to_have_text("First")
            await message.fill("An unsent follow-up")
            await switch("Emma")
            await expect(message).to_have_value("")
            await expect(page.get_by_text("Remember this question")).to_have_count(0)
            await switch("Alex")
            await expect(message).to_have_value("An unsent follow-up")
            await page.get_by_role("button", name="Stop reply").click()
            await expect(page.get_by_text("Reply stopped.")).to_be_visible()
            await page.reload()
            retry = page.get_by_role("button", name="Retry reply")
            await expect(retry).to_be_visible()
            await expect(page.locator(".msg.me")).to_have_count(1)
            generation.set()
            await retry.click()
            await expect(page.locator(".msg.them").last).to_contain_text("First reply.")
            assert [m["content"] for m in requests[-1]["messages"] if m["role"] == "user"] == ["Remember this question"]
            await expect(page.locator(".msg.me")).to_have_count(1)
            await page.get_by_role("button", name="Work", exact=True).click()
            await expect(page.locator(".msg.me")).to_have_count(0)
            await message.fill("Interrupted in Work")
            await message.press("Enter")
            await expect(page.locator(".msg.them").last).to_have_text("First")
            await switch("Alex · Personal")
            interrupt.set()
            await expect(page.locator(".msg.me")).to_have_text("Remember this question")
            await switch("Alex · Work")
            await expect(retry).to_be_visible()
            await retry.click()
            await expect(page.locator(".msg.them").last).to_contain_text("First reply.")
            await expect(page.locator(".msg.me")).to_have_text("Interrupted in Work")
            await switch("Alex · Personal")
            await expect(page.locator(".msg.me")).to_have_count(1)
            await page.get_by_role("button", name="Privacy veil", exact=True).click()
            await expect(page.locator("#veilExit")).to_be_visible()
            await page.locator("#veilExit").click()
            for width, scheme in [(375, "dark"), (1100, "light")]:
                await page.set_viewport_size({"width": width, "height": 800})
                await page.emulate_media(color_scheme=scheme)
                await switcher.click()
                await expect(page.get_by_role("dialog")).to_be_visible()
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                await page.get_by_role("searchbox").fill("NoSuchCharacter")
                await expect(page.get_by_text("No matching conversations.")).to_be_visible()
                await page.keyboard.press("Escape")
                await expect(switcher).to_be_focused()
            await switcher.click()
            await page.get_by_role("searchbox").fill("Interrupted in Work")
            await expect(page.locator(".thread-row")).to_have_count(1)
            await page.locator(".thread-row").click()
            await expect(page.locator(".msg.me")).to_have_text("Interrupted in Work")
            await switch("Alex · Personal")
            await page.evaluate("navigator.serviceWorker.ready")
            shell = await page.evaluate("""async () =>
                (await (await caches.open('haku-chat-v3')).keys()).map(r => new URL(r.url).pathname)""")
            assert {"/", "/media/icon-192.png", "/media/icon-512.png", "/studio.css", "/studio.js", "/media/haku-still.webp"} <= set(shell)
            assert all(not path.startswith(("/api/", "/v1/")) for path in shell)
            await page.reload()
            await context.set_offline(True)
            await page.reload()
            await expect(page.locator(".msg.me")).to_have_text("Remember this question")
            assert not errors, errors
            print("Passed chat recovery, thread isolation, responsive controls, privacy veil and offline shell.")
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
