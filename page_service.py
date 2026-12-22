"""LAN page service: render the next image for the thin Pi display client."""

from io import BytesIO

from fastapi import FastAPI, Response

from static_view import make_page

app = FastAPI(title="Daily Paper page service")


@app.get("/api/next-image", response_class=Response)
def next_image() -> Response:
    """For now every request returns the same static page; cycling comes later."""
    buffer = BytesIO()
    make_page((1600, 1200)).save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})
