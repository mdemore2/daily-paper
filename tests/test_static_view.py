import unittest
from unittest.mock import patch
from PIL import Image, ImageChops

import tempfile
from pathlib import Path

import static_view
from static_view import main, make_page


class StaticViewTests(unittest.TestCase):
    def test_page_is_portrait_and_contains_visible_content(self):
        image = make_page((1200, 1600))

        self.assertEqual(image.size, (1200, 1600))
        self.assertEqual(image.mode, "RGB")
        blank = Image.new("RGB", image.size, "#f8f6ef")
        self.assertIsNotNone(ImageChops.difference(image, blank).getbbox())

    def test_portrait_subtitle_uses_large_multiline_text(self):
        image = make_page((1200, 1600))
        region = (96, 512, 1104, 960)
        background = Image.new("RGB", image.size, "#f8f6ef")
        bounds = ImageChops.difference(image.crop(region), background.crop(region)).getbbox()
        assert bounds is not None
        self.assertGreater(bounds[3] - bounds[1], 150)

    def test_portrait_footer_is_legible_size(self):
        image = make_page((1200, 1600))
        region = (96, 1200, 1104, 1450)
        background = Image.new("RGB", image.size, "#f8f6ef")
        bounds = ImageChops.difference(image.crop(region), background.crop(region)).getbbox()
        assert bounds is not None
        self.assertGreater(bounds[3] - bounds[1], 40)

    def test_missing_font_fails_instead_of_silently_using_tiny_default(self):
        with patch("static_view.ImageFont.truetype", side_effect=OSError("font unavailable")):
            with patch("static_view.ImageFont.load_default") as fallback:
                with self.assertRaisesRegex(RuntimeError, "font"):
                    static_view._font(100)
        fallback.assert_not_called()

    def test_service_container_installs_scalable_fonts(self):
        dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text()
        self.assertIn("fonts-dejavu-core", dockerfile)
        self.assertIn("live_pages.py", dockerfile)
        self.assertIn("httpx", (Path(__file__).resolve().parents[1] / "requirements-service.txt").read_text())

    def test_preview_creates_1200_by_1600_png_without_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory) / "preview.png"
            main(["--preview", str(preview)])
            with Image.open(preview) as image:
                self.assertEqual(image.size, (1200, 1600))
                self.assertEqual(image.format, "PNG")


if __name__ == "__main__":
    unittest.main()
