"""LAN page service: render alternating live pages for the thin Pi client."""

from collections.abc import Callable
from io import BytesIO
import logging
from threading import BoundedSemaphore, Lock

import httpx
from fastapi import FastAPI, HTTPException, Response
from PIL import Image

from live_pages import DataUnavailable, fetch_news, fetch_xkcd, render_news, render_xkcd
from static_view import make_page

LOGGER = logging.getLogger(__name__)
SIZE = (1200, 1600)


def _xkcd_page() -> Image.Image:
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        return render_xkcd(fetch_xkcd(client))


def _news_page() -> Image.Image:
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        return render_news(fetch_news(client))


def create_app(pages: list[tuple[str, Callable[[], Image.Image]]] | None = None) -> FastAPI:
    app = FastAPI(title="Daily Paper page service")
    rotation = pages if pages is not None else [("xkcd", _xkcd_page), ("news", _news_page)]
    if not rotation or len({name for name, _ in rotation}) != len(rotation):
        raise ValueError("Page rotation needs unique named pages")
    next_index = 0
    lock = Lock()
    fetch_slots = BoundedSemaphore(2)

    def image_response(name: str, renderer: Callable[[], Image.Image]) -> Response:
        if not fetch_slots.acquire(blocking=False):
            raise HTTPException(503, "Page service busy; previous display remains")
        try:
            image = renderer()
            if image.size != SIZE or image.mode != "RGB":
                raise ValueError("Page must be an RGB 1200x1600 image")
            buffer = BytesIO()
            image.save(buffer, format="PNG")
        except DataUnavailable as error:
            LOGGER.warning("Page %s unavailable: %s", name, error)
            raise HTTPException(503, "Live page unavailable; previous display remains") from error
        finally:
            fetch_slots.release()
        return Response(buffer.getvalue(), media_type="image/png", headers={
            "Cache-Control": "no-store", "X-Daily-Paper-Page": name,
        })

    @app.get("/api/next-image", response_class=Response)
    def next_image() -> Response:
        """Every request advances once, even if that feed is unavailable."""
        nonlocal next_index
        with lock:
            name, renderer = rotation[next_index]
            next_index = (next_index + 1) % len(rotation)
        return image_response(name, renderer)

    @app.get("/api/preview/{name}", response_class=Response)
    def preview(name: str) -> Response:
        """Render one named page without consuming the Pi's next turn."""
        if name == "static":
            return image_response(name, lambda: make_page(SIZE))
        for page_name, renderer in rotation:
            if name == page_name:
                return image_response(name, renderer)
        raise HTTPException(404, "Unknown page")

    return app


app = create_app()
