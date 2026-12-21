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
    except OSError:
        return ImageFont.load_default()


def make_page(resolution: tuple[int, int]) -> Image.Image:
    """Draw a static page at the display's native resolution."""
    width, height = resolution
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    margin = int(width * 0.08)
    draw.rectangle((margin, int(height * 0.12), margin + int(width * 0.12), int(height * 0.135)), fill=ACCENT)
    draw.text((margin, int(height * 0.22)), "DAILY PAPER", font=_font(int(height * 0.087), bold=True), fill=INK)
    draw.text((margin, int(height * 0.37)), "Your home display is ready.", font=_font(int(height * 0.043)), fill=INK)
    draw.line((margin, int(height * 0.73), width - margin, int(height * 0.73)), fill=INK, width=max(2, int(height * 0.003)))
    draw.text((margin, int(height * 0.78)), "FIRST EDITION  /  DISPLAY TEST", font=_font(int(height * 0.025), bold=True), fill=ACCENT)
    return image


def show_page(display) -> None:
    """Send one page to the attached Inky and refresh it once."""
    display.set_image(make_page(display.resolution))
    display.show()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Show one Daily Paper test page.")
    parser.add_argument("--preview", type=Path, help="Save a 1600x1200 PNG instead of accessing hardware")
    args = parser.parse_args(argv)
    if args.preview:
        make_page((1600, 1200)).save(args.preview, format="PNG")
        print(f"Preview saved to {args.preview}")
    else:
        from inky.auto import auto

        display = auto()
        show_page(display)
        print("Page sent to Inky display")


if __name__ == "__main__":
    main()
