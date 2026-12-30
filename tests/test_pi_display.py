import io
import os
import signal
import struct
import tempfile
import unittest
import zlib
from threading import Event
from types import SimpleNamespace
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import URLError

from PIL import Image

import pi_display
from pi_display import display_next_image, fetch_next_image, load_settings, main, run_loop


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, content_type: str = "image/png"):
        super().__init__(body)
        self.headers = Message()
        self.headers.add_header("Content-Type", content_type)


class PiDisplayTests(unittest.TestCase):
    def test_fetch_next_image_decodes_portrait_server_png(self):
        buffer = io.BytesIO()
        Image.new("RGB", (1200, 1600), "navy").save(buffer, format="PNG")
        with patch("pi_display.urlopen", return_value=FakeResponse(buffer.getvalue())) as open_url:
            image = fetch_next_image("http://192.0.2.1:8000")

        self.assertEqual(open_url.call_args.args[0].full_url, "http://192.0.2.1:8000/api/next-image")
        self.assertEqual(image.size, (1200, 1600))
        self.assertEqual(image.mode, "RGB")
    def test_fetch_rejects_oversized_png_header_before_decode(self):
        buffer = io.BytesIO()
        Image.new("RGB", (1, 1), "navy").save(buffer, format="PNG")
        png = bytearray(buffer.getvalue())
        png[16:24] = struct.pack(">II", 4000, 4000)
        png[29:33] = struct.pack(">I", zlib.crc32(png[12:29]))
        with patch("pi_display.urlopen", return_value=FakeResponse(bytes(png))):
            with patch.object(Image.Image, "load", side_effect=AssertionError("decoded oversized image")) as decode:
                with self.assertRaisesRegex(ValueError, "dimensions"):
                    fetch_next_image("http://192.0.2.1:8000")
        decode.assert_not_called()
    def test_display_rotates_portrait_image_to_native_panel_orientation(self):
        class FakeDisplay:
            resolution = (1600, 1200)

            def __init__(self):
                self.image = None
                self.refreshes = 0

            def set_image(self, image):
                self.image = image

            def show(self):
                self.refreshes += 1

        image = Image.new("RGB", (1200, 1600), "navy")
        image.putpixel((0, 0), (255, 0, 0))
        display = FakeDisplay()
        with patch("pi_display.fetch_next_image", return_value=image) as fetch:
            display_next_image(display, "http://192.0.2.1:8000")

        fetch.assert_called_once_with("http://192.0.2.1:8000")
        self.assertEqual(display.image.size, display.resolution)
        self.assertEqual(display.image.getpixel((0, 1199)), (255, 0, 0))
        self.assertEqual(display.refreshes, 1)
    def test_display_can_rotate_portrait_image_for_opposite_mount(self):
        class FakeDisplay:
            resolution = (1600, 1200)
            image = None
            def set_image(self, image):
                self.image = image
            def show(self):
                pass
        image = Image.new("RGB", (1200, 1600), "navy")
        image.putpixel((0, 0), (255, 0, 0))
        display = FakeDisplay()
        with patch("pi_display.fetch_next_image", return_value=image):
            display_next_image(display, "http://192.0.2.1:8000", rotation=270)
        self.assertEqual(display.image.getpixel((1599, 0)), (255, 0, 0))
    def test_mismatched_image_does_not_refresh_display(self):
        class FakeDisplay:
            resolution = (1600, 1200)
            refreshes = 0

            def set_image(self, image):
                self.image = image

            def show(self):
                self.refreshes += 1

        display = FakeDisplay()
        with patch("pi_display.fetch_next_image", return_value=Image.new("RGB", (800, 600))):
            with self.assertRaisesRegex(ValueError, "resolution"):
                display_next_image(display, "http://192.0.2.1:8000")
        self.assertEqual(display.refreshes, 0)
    def test_env_can_set_one_minute_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text("PAGE_SERVICE_URL=http://192.0.2.1:8000\nREFRESH_SECONDS=60\n")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(load_settings(env_file), ("http://192.0.2.1:8000", 60))
    def test_env_can_choose_opposite_portrait_rotation(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text("PAGE_SERVICE_URL=http://192.0.2.1:8000\nDISPLAY_ROTATION=270\n")
            with patch.dict(os.environ, {}, clear=True):
                load_settings(env_file)
                self.assertEqual(pi_display.load_rotation(), 270)
    def test_rotation_defaults_to_ninety_degrees(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(pi_display.load_rotation(), 90)
    def test_rotation_rejects_non_portrait_values(self):
        for value in ("0", "180", "bogus"):
            with self.subTest(value=value), patch.dict(os.environ, {"DISPLAY_ROTATION": value}, clear=True):
                with self.assertRaisesRegex(ValueError, "DISPLAY_ROTATION"):
                    pi_display.load_rotation()
    def test_env_rejects_url_query_or_fragment(self):
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ("?preview=1", "#preview", "?", "#"):
                with self.subTest(suffix=suffix):
                    with patch.dict(os.environ, {"PAGE_SERVICE_URL": "http://192.0.2.1:8000" + suffix}, clear=True):
                        with self.assertRaisesRegex(ValueError, "PAGE_SERVICE_URL"):
                            load_settings(Path(folder) / "missing.env")
    def test_loop_retries_after_network_failure_at_configured_interval(self):
        sleeps = []

        def fake_sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) == 2:
                raise StopIteration

        with patch("pi_display.display_next_image", side_effect=[URLError("offline"), None]) as refresh:
            with self.assertRaises(StopIteration):
                run_loop(object(), "http://192.0.2.1:8000", 60, sleep=fake_sleep)

        self.assertEqual(refresh.call_count, 2)
        self.assertEqual(sleeps, [60, 60])
    def test_loop_stops_after_current_refresh_when_requested(self):
        stop = Event()
        def refresh(*_args, **_kwargs):
            stop.set()
        with patch("pi_display.display_next_image", side_effect=refresh) as update:
            run_loop(object(), "http://192.0.2.1:8000", 60, stop_event=stop)
        update.assert_called_once()
    def test_loop_uses_configured_rotation(self):
        stop = Event()
        display = object()
        with patch("pi_display.display_next_image", side_effect=lambda *_args, **_kwargs: stop.set()) as update:
            run_loop(display, "http://192.0.2.1:8000", 60, stop_event=stop, rotation=270)
        update.assert_called_once_with(display, "http://192.0.2.1:8000", rotation=270)
    def test_main_starts_loop_with_loaded_settings_and_display(self):
        display = object()
        with patch("pi_display.load_settings", return_value=("http://192.0.2.1:8000", 300)):
            with patch("pi_display.run_loop") as loop:
                main(display_factory=lambda: display)
        self.assertEqual(loop.call_args.args, (display, "http://192.0.2.1:8000", 300))
        self.assertIsInstance(loop.call_args.kwargs["stop_event"], Event)
    def test_main_passes_configured_rotation_to_loop(self):
        with patch("pi_display.load_settings", return_value=("http://192.0.2.1:8000", 300)):
            with patch("pi_display.load_rotation", return_value=270):
                with patch("pi_display.run_loop") as loop:
                    main(display_factory=object)
        self.assertEqual(loop.call_args.kwargs["rotation"], 270)
    def test_sigterm_stops_client_and_releases_inky_resources(self):
        display = SimpleNamespace(_gpio=Mock(), _spi_bus=Mock())
        with patch("pi_display.load_settings", return_value=("http://192.0.2.1:8000", 300)):
            with patch("signal.getsignal", return_value=signal.SIG_DFL):
                with patch("signal.signal") as install:
                    with patch("pi_display.run_loop") as loop:
                        def terminate(*args, **kwargs):
                            handlers = {call.args[0]: call.args[1] for call in install.call_args_list}
                            handlers[signal.SIGTERM](signal.SIGTERM, None)
                        loop.side_effect = terminate
                        main(display_factory=lambda: display)
        self.assertTrue(loop.call_args.kwargs["stop_event"].is_set())
        display._spi_bus.close.assert_called_once_with()
        display._gpio.release.assert_called_once_with()
        install.assert_any_call(signal.SIGTERM, signal.SIG_DFL)


if __name__ == "__main__":
    unittest.main()
