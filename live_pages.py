"""Bounded, keyless live feeds rendered on the Docker host."""

from dataclasses import dataclass
from io import BytesIO
import json
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

import httpx
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from static_view import ACCENT, BACKGROUND, INK, _font

NEWS_URL = "https://feeds.npr.org/1001/rss.xml"
XKCD_URL = "https://xkcd.com/info.0.json"
MAX_FEED_BYTES = 1_000_000
MAX_IMAGE_BYTES = 5_000_000


class DataUnavailable(Exception):
    """A feed cannot be safely rendered right now."""


@dataclass(frozen=True)
class Comic:
    number: int
    title: str
    image: Image.Image


def _get_bytes(client: httpx.Client, url: str, limit: int, content_types: tuple[str, ...]) -> bytes:
    try:
        with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
                raise DataUnavailable("Compressed feeds are not supported")
            content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if content_type not in content_types:
                raise DataUnavailable("Unexpected feed content type")
            data = bytearray()
            for chunk in response.iter_raw():
                if len(chunk) > limit - len(data):
                    raise DataUnavailable("Feed exceeds byte limit")
                data.extend(chunk)
            return bytes(data)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise DataUnavailable("Feed request failed") from error


def fetch_news(client: httpx.Client) -> list[str]:
    """Read at most five headlines from NPR's public RSS feed."""
    data = _get_bytes(client, NEWS_URL, MAX_FEED_BYTES, ("text/xml", "application/rss+xml", "application/xml"))
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise DataUnavailable("Invalid news feed") from error
    headlines = []
    for item in root.findall("./channel/item")[:5]:
        title = " ".join((item.findtext("title") or "").split())[:180]
        if title:
            headlines.append(title)
    if not headlines:
        raise DataUnavailable("News feed has no headlines")
    return headlines


def fetch_xkcd(client: httpx.Client) -> Comic:
    """Fetch the current comic; only its official image host is allowed."""
    metadata = _get_bytes(client, XKCD_URL, 16_000, ("application/json",))
    try:
        comic = json.loads(metadata)
    except (ValueError, UnicodeError) as error:
        raise DataUnavailable("Invalid comic metadata") from error
    if not isinstance(comic, dict):
        raise DataUnavailable("Invalid comic metadata")
    number, title, image_url = comic.get("num"), comic.get("title"), comic.get("img")
    if type(number) is not int or number <= 0 or not isinstance(title, str) or not title.strip() or not isinstance(image_url, str):
        raise DataUnavailable("Incomplete comic metadata")
    if any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in image_url):
        raise DataUnavailable("Invalid comic image URL")
    try:
        parsed = urlsplit(image_url)
        port = parsed.port
    except ValueError as error:
        raise DataUnavailable("Invalid comic image URL") from error
    if (parsed.scheme != "https" or parsed.hostname != "imgs.xkcd.com" or
            port not in (None, 443) or parsed.username or parsed.password or
            not parsed.path.startswith("/comics/") or parsed.query or parsed.fragment):
        raise DataUnavailable("Untrusted comic image URL")
    data = _get_bytes(client, image_url, MAX_IMAGE_BYTES, ("image/png", "image/jpeg", "image/gif"))
    try:
        with Image.open(BytesIO(data)) as source:
            width, height = source.size
            if not width or not height or width > 5000 or height > 5000 or width * height > 8_000_000:
                raise DataUnavailable("Comic image dimensions exceed limit")
            source.load()
            image = source.convert("RGB")
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError) as error:
        raise DataUnavailable("Invalid comic image") from error
    return Comic(number, " ".join(title.split())[:140], image)


def _lines(draw: ImageDraw.ImageDraw, text: str, size: int, width: int, maximum: int) -> list[str]:
    face = _font(size)
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if draw.textlength(candidate, font=face) <= width:
            line = candidate
        else:
            if line:
                lines.append(line)
                line = ""
            for char in word:
                if line and draw.textlength(line + char, font=face) > width:
                    lines.append(line)
                    line = ""
                line += char
    if line:
        lines.append(line)
    visible = lines[:maximum]
    if len(lines) > maximum and visible:
        last = visible[-1]
        while last and draw.textlength(last + "…", font=face) > width:
            last = last[:-1]
        visible[-1] = last.rstrip() + "…"
    return visible


def _canvas(section: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (1200, 1600), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rectangle((96, 90, 240, 109), fill=ACCENT)
    draw.text((96, 135), "DAILY PAPER", font=_font(43, bold=True), fill=INK)
    draw.text((1104, 145), section, font=_font(25, bold=True), fill=ACCENT, anchor="ra")
    draw.line((96, 219, 1104, 219), fill=INK, width=3)
    return image, draw


def render_xkcd(comic: Comic) -> Image.Image:
    image, draw = _canvas("COMIC")
    for index, line in enumerate(_lines(draw, comic.title, 58, 1008, 2)):
        draw.text((96, 250 + index * 77), line, font=_font(58, bold=True), fill=INK)
    illustration = ImageOps.contain(comic.image.convert("RGB"), (1008, 1020), Image.Resampling.LANCZOS)
    image.paste(illustration, ((1200 - illustration.width) // 2, 400 + (1020 - illustration.height) // 2))
    draw.line((96, 1460, 1104, 1460), fill=INK, width=2)
    draw.text((96, 1487), f"XKCD  #{comic.number}", font=_font(31, bold=True), fill=ACCENT)
    draw.text((1104, 1487), f"xkcd.com/{comic.number}", font=_font(27), fill=INK, anchor="ra")
    return image


def render_news(headlines: list[str]) -> Image.Image:
    image, draw = _canvas("LIVE NEWS")
    draw.text((96, 255), "TOP STORIES", font=_font(65, bold=True), fill=INK)
    for index, headline in enumerate(headlines[:5]):
        top = 395 + index * 208
        draw.text((96, top), f"{index + 1:02d}", font=_font(40, bold=True), fill=ACCENT)
        for line_index, line in enumerate(_lines(draw, headline, 48, 890, 2)):
            draw.text((210, top + line_index * 66), line, font=_font(48), fill=INK)
        draw.line((96, top + 169, 1104, top + 169), fill="#bdc4c2", width=2)
    draw.text((96, 1510), "SOURCE  /  NPR NEWS RSS", font=_font(28, bold=True), fill=ACCENT)
    return image
