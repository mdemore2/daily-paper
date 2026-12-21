import unittest
from PIL import Image, ImageChops

import tempfile
from pathlib import Path

from static_view import main, make_page, show_page


class StaticViewTests(unittest.TestCase):
    def test_page_matches_inky_resolution_and_contains_visible_content(self):
        image = make_page((1600, 1200))

        self.assertEqual(image.size, (1600, 1200))
        self.assertEqual(image.mode, "RGB")
        blank = Image.new("RGB", image.size, "#f8f6ef")
        self.assertIsNotNone(ImageChops.difference(image, blank).getbbox())
    def test_show_page_sends_native_image_and_refreshes_once(self):
        class FakeDisplay:
            resolution = (1600, 1200)

            def __init__(self):
                self.image = None
                self.refreshes = 0

            def set_image(self, image):
                self.image = image

            def show(self):
                self.refreshes += 1

        display = FakeDisplay()
        show_page(display)

        self.assertEqual(display.image.size, display.resolution)
        self.assertEqual(display.refreshes, 1)
    def test_preview_creates_1600_by_1200_png_without_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory) / "preview.png"
            main(["--preview", str(preview)])
            with Image.open(preview) as image:
                self.assertEqual(image.size, (1600, 1200))
                self.assertEqual(image.format, "PNG")


if __name__ == "__main__":
    unittest.main()
