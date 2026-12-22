import io
import unittest

import httpx
from PIL import Image

from page_service import app


class PageServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_next_image_returns_native_resolution_png_without_cache(self):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/next-image")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertEqual(response.headers["cache-control"], "no-store")
        with Image.open(io.BytesIO(response.content)) as image:
            self.assertEqual(image.size, (1600, 1200))
            self.assertEqual(image.format, "PNG")


if __name__ == "__main__":
    unittest.main()
