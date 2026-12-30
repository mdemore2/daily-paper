"""Live feed adapters and page rotation without external network in unit tests."""

from io import BytesIO
import gzip
import json
import struct
import unittest
import zlib

import httpx
from PIL import Image, ImageChops, ImageDraw

from live_pages import Comic, DataUnavailable, _lines, fetch_news, fetch_xkcd, render_news, render_xkcd


def streamed(body: bytes, content_type: str) -> httpx.Response:
    return httpx.Response(200, stream=httpx.ByteStream(body), headers={"content-type": content_type})


class LivePageTests(unittest.TestCase):
    def test_live_pages_are_portrait_and_contain_content(self):
        comic = Comic(123, "Sample comic", Image.new("RGB", (350, 180), "black"))
        for image in (render_xkcd(comic), render_news(["First story", "Second story"])):
            self.assertEqual(image.size, (1200, 1600))
            self.assertEqual(image.mode, "RGB")
            background = Image.new("RGB", image.size, "#f8f6ef")
            self.assertIsNotNone(ImageChops.difference(image, background).getbbox())

    def test_npr_feed_extracts_bounded_headlines(self):
        rss = b"<rss><channel><item><title>First story</title></item><item><title>Second story</title></item></channel></rss>"
        client = httpx.Client(transport=httpx.MockTransport(lambda _: streamed(rss, "text/xml")))
        with client:
            headlines = fetch_news(client)
        self.assertEqual(headlines, ["First story", "Second story"])

    def test_xkcd_loads_bounded_image_from_official_comic_host(self):
        buffer = BytesIO()
        Image.new("RGB", (350, 180), "white").save(buffer, "PNG")
        requests = []

        def respond(request):
            requests.append(str(request.url))
            if request.url.host == "xkcd.com":
                payload = {"num": 123, "title": "Sample comic", "alt": "A description", "img": "https://imgs.xkcd.com/comics/sample.png"}
                return streamed(json.dumps(payload).encode(), "application/json")
            return streamed(buffer.getvalue(), "image/png")

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            comic = fetch_xkcd(client)
        self.assertEqual((comic.number, comic.title, comic.image.size), (123, "Sample comic", (350, 180)))
        self.assertEqual(requests, ["https://xkcd.com/info.0.json", "https://imgs.xkcd.com/comics/sample.png"])

    def test_xkcd_rejects_untrusted_image_url_without_fetching_it(self):
        requests = []

        def respond(request):
            requests.append(str(request.url))
            return streamed(b'{"num":123,"title":"Bad","img":"http://127.0.0.1/private"}', "application/json")

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaises(DataUnavailable):
                fetch_xkcd(client)
        self.assertEqual(requests, ["https://xkcd.com/info.0.json"])

    def test_malformed_comic_url_is_a_recoverable_feed_error(self):
        payload = {"num": 123, "title": "Bad", "img": "https://imgs.xkcd.com:bad/comics/a.png"}
        with httpx.Client(transport=httpx.MockTransport(lambda _: streamed(json.dumps(payload).encode(), "application/json"))) as client:
            with self.assertRaises(DataUnavailable):
                fetch_xkcd(client)

    def test_compressed_feed_is_rejected_before_decoding(self):
        compressed = gzip.compress(b"A" * 3_000_000)
        response = lambda _: httpx.Response(200, content=compressed, headers={
            "content-type": "text/xml", "content-encoding": "gzip",
        })
        with httpx.Client(transport=httpx.MockTransport(response)) as client:
            with self.assertRaisesRegex(DataUnavailable, "Compressed"):
                fetch_news(client)

    def test_malformed_unicode_and_nul_image_urls_are_feed_errors(self):
        for bad in ("https://imgs.xkcd.com/comics/\ud800.png", "https://imgs.xkcd.com/comics/a\x00.png"):
            with self.subTest(url=repr(bad)):
                payload = {"num": 123, "title": "Bad", "img": bad}
                body = json.dumps(payload).encode("ascii")
                with httpx.Client(transport=httpx.MockTransport(lambda _: streamed(body, "application/json"))) as client:
                    with self.assertRaises(DataUnavailable):
                        fetch_xkcd(client)

    def test_oversized_image_header_is_a_recoverable_feed_error(self):
        buffer = BytesIO()
        Image.new("RGB", (1, 1), "white").save(buffer, "PNG")
        image_bytes = bytearray(buffer.getvalue())
        image_bytes[16:24] = struct.pack(">II", 20_000, 20_000)
        image_bytes[29:33] = struct.pack(">I", zlib.crc32(image_bytes[12:29]))
        payload = {"num": 123, "title": "Oversized", "img": "https://imgs.xkcd.com/comics/oversized.png"}

        def respond(request):
            if request.url.host == "xkcd.com":
                return streamed(json.dumps(payload).encode(), "application/json")
            return streamed(bytes(image_bytes), "image/png")

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaises(DataUnavailable):
                fetch_xkcd(client)

    def test_unbroken_headline_cannot_overflow_the_card(self):
        draw = ImageDraw.Draw(Image.new("RGB", (1200, 1600)))
        lines = _lines(draw, "X" * 400, 48, 890, 2)
        self.assertTrue(lines)
        from static_view import _font
        self.assertTrue(all(draw.textlength(line, font=_font(48)) <= 890 for line in lines))

    def test_malformed_unicode_in_comic_title_does_not_break_rendering(self):
        buffer = BytesIO()
        Image.new("RGB", (10, 10), "white").save(buffer, "PNG")
        payload = {"num": 123, "title": "Bad\ud800title", "img": "https://imgs.xkcd.com/comics/a.png"}

        def respond(request):
            if request.url.host == "xkcd.com":
                return streamed(json.dumps(payload).encode(), "application/json")
            return streamed(buffer.getvalue(), "image/png")

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            comic = fetch_xkcd(client)
        self.assertEqual(render_xkcd(comic).size, (1200, 1600))


if __name__ == "__main__":
    unittest.main()
