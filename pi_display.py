"""Thin Raspberry Pi client: fetch an image from the LAN service for Inky."""

from io import BytesIO
import os
from pathlib import Path
import signal
from threading import Event
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from PIL import Image

MAX_IMAGE_BYTES = 10_000_000
MAX_IMAGE_WIDTH = 1600
MAX_IMAGE_HEIGHT = 1200
MAX_IMAGE_PIXELS = MAX_IMAGE_WIDTH * MAX_IMAGE_HEIGHT


def load_settings(env_path: Path = Path(".env")) -> tuple[str, int]:
    """Load the private LAN URL and display refresh interval."""
    load_dotenv(dotenv_path=env_path, override=False)
    base_url = os.getenv("PAGE_SERVICE_URL", "").strip().rstrip("/")
    parsed = urlsplit(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path or "?" in base_url or "#" in base_url:
        raise ValueError("PAGE_SERVICE_URL must be an http(s) server URL with no path, query, or fragment")
    try:
        interval = int(os.getenv("REFRESH_SECONDS", "300"))
    except ValueError as error:
        raise ValueError("REFRESH_SECONDS must be a positive integer") from error
    if interval <= 0:
        raise ValueError("REFRESH_SECONDS must be a positive integer")
    return base_url, interval


def fetch_next_image(base_url: str) -> Image.Image:
    """Get the next PNG from the page service without local rendering."""
    request = Request(base_url.rstrip("/") + "/api/next-image", headers={"Accept": "image/png", "Cache-Control": "no-cache"})
    with urlopen(request, timeout=20) as response:
        if response.headers.get_content_type() != "image/png":
            raise ValueError("Page service did not return a PNG")
        data = response.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Page service image is too large")
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG":
            raise ValueError("Page service image is not a PNG")
        width, height = image.size
        if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT or width * height > MAX_IMAGE_PIXELS:
            raise ValueError("Page service image dimensions exceed display limits")
        image.load()
        return image.convert("RGB")


def display_next_image(display, base_url: str) -> None:
    """Update the screen only after a complete image has been fetched."""
    image = fetch_next_image(base_url)
    if image.size != display.resolution:
        raise ValueError(f"Image resolution {image.size} does not match display resolution {display.resolution}")
    display.set_image(image)
    display.show()


def run_loop(display, base_url: str, interval: int, sleep=time.sleep, stop_event: Event | None = None) -> None:
    """Fetch immediately, then repeat until stopped; preserve the last image on errors."""
    while stop_event is None or not stop_event.is_set():
        try:
            display_next_image(display, base_url)
        except (URLError, OSError, ValueError) as error:
            print(f"Display update failed; retaining last image: {error}", flush=True)
        if stop_event is None:
            sleep(interval)
        else:
            stop_event.wait(interval)


def release_display(display) -> None:
    """Release the Inky 13.3 driver's GPIO request and SPI bus on exit."""
    close = getattr(display, "close", None)
    if callable(close):
        close()
        return
    try:
        spi = getattr(display, "_spi_bus", None)
        if spi is not None:
            spi.close()
    finally:
        gpio = getattr(display, "_gpio", None)
        if gpio is not None:
            gpio.release()


def main(display_factory=None) -> None:
    base_url, interval = load_settings()
    if display_factory is None:
        from inky.auto import auto

        display_factory = auto
    display = display_factory()
    stop = Event()
    previous_handlers = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, lambda _signum, _frame: stop.set())
        run_loop(display, base_url, interval, stop_event=stop)
    finally:
        try:
            release_display(display)
        finally:
            for sig, handler in previous_handlers.items():
                signal.signal(sig, handler)


if __name__ == "__main__":
    main()
