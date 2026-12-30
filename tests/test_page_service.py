import asyncio
import io
from threading import Event, Lock
import unittest

import httpx
from PIL import Image

from page_service import create_app


class PageServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_next_image_returns_portrait_png_without_cache(self):
        app = create_app(pages=[("sample", lambda: Image.new("RGB", (1200, 1600), "white"))])
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/next-image")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["x-daily-paper-page"], "sample")
        with Image.open(io.BytesIO(response.content)) as image:
            self.assertEqual(image.size, (1200, 1600))
            self.assertEqual(image.format, "PNG")

    async def test_rotation_and_preview_do_not_advance_each_other(self):
        pages = [
            ("xkcd", lambda: Image.new("RGB", (1200, 1600), "white")),
            ("news", lambda: Image.new("RGB", (1200, 1600), "black")),
        ]
        app = create_app(pages=pages)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            preview = await client.get("/api/preview/news")
            labels = [(await client.get("/api/next-image")).headers["x-daily-paper-page"] for _ in range(3)]
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(labels, ["xkcd", "news", "xkcd"])

    async def test_failed_feed_does_not_send_a_broken_frame_and_next_call_advances(self):
        from live_pages import DataUnavailable

        def fail():
            raise DataUnavailable("offline")

        app = create_app(pages=[("xkcd", fail), ("news", lambda: Image.new("RGB", (1200, 1600), "white"))])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            failed = await client.get("/api/next-image")
            recovered = await client.get("/api/next-image")
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(recovered.headers["x-daily-paper-page"], "news")

    async def test_live_fetches_are_bounded_under_concurrent_requests(self):
        entered = Event()
        release = Event()
        lock = Lock()
        active = 0

        def slow_page():
            nonlocal active
            with lock:
                active += 1
                if active == 2:
                    entered.set()
            release.wait(3)
            return Image.new("RGB", (1200, 1600), "white")

        app = create_app(pages=[("slow", slow_page)])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            try:
                first = asyncio.create_task(client.get("/api/next-image"))
                second = asyncio.create_task(client.get("/api/preview/slow"))
                self.assertTrue(await asyncio.to_thread(entered.wait, 3))
                busy = await client.get("/api/preview/slow")
                self.assertEqual(busy.status_code, 503)
            finally:
                release.set()
            self.assertEqual((await first).status_code, 200)
            self.assertEqual((await second).status_code, 200)


if __name__ == "__main__":
    unittest.main()
