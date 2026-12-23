"""A single, network-free proof-of-life page for an Inky Impression display."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKGROUND = "#f8f6ef"
INK = "#202a30"
ACCENT = "#b34332"


def _font(size: int, bold: bool = False):
    face = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(face, size)
    except OSError as error:
        raise RuntimeError("DejaVu font unavailable; install fonts-dejavu-core on the page service") from error


def make_page(resolution: tuple[int, int]) -> Image.Image:
    """Draw a static page at the display's native resolution."""
    width, height = resolution
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    margin = int(width * 0.08)
    draw.rectangle((margin, int(height * 0.12), margin + int(width * 0.12), int(height * 0.135)), fill=ACCENT)
    draw.text((margin, int(height * 0.22)), "DAILY PAPER", font=_font(int(height * 0.087), bold=True), fill=INK)
    draw.text((margin, int(height * 0.34)), "Your home display", font=_font(int(height * 0.055)), fill=INK)
    draw.text((margin, int(height * 0.45)), "is ready.", font=_font(int(height * 0.055)), fill=INK)
    draw.line((margin, int(height * 0.73), width - margin, int(height * 0.73)), fill=INK, width=max(2, int(height * 0.003)))
    draw.text((margin, int(height * 0.78)), "FIRST EDITION  /  DISPLAY TEST", font=_font(int(height * 0.034), bold=True), fill=ACCENT)
    return image


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Preview one Daily Paper service page.")
    parser.add_argument("--preview", required=True, type=Path, help="Save a 1200x1600 portrait PNG without accessing hardware")
    args = parser.parse_args(argv)
    make_page((1200, 1600)).save(args.preview, format="PNG")
    print(f"Preview saved to {args.preview}")


if __name__ == "__main__":
    main()
