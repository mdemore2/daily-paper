# Daily Paper

Home e-paper display for a 13.3-inch Pimoroni Inky Impression on a Raspberry Pi Zero W.

## Architecture

- **Docker host on your local network:** `page_service.py` renders a 1200×1600 portrait PNG at `GET /api/next-image`. The Docker image installs DejaVu fonts so text stays at its intended size. Requests alternate between the latest xkcd comic (with credit) and up to five NPR headlines. The Pi never calls those providers or renders page layouts.
- **Pi:** `pi_display.py` fetches the portrait PNG, validates its dimensions, rotates it 90° to the panel's native 1600×1200 buffer, and calls Inky `set_image()` / `show()`. If the page is upside down on your mounting, set `DISPLAY_ROTATION=270` in the Pi's private `.env`. It fetches immediately on startup, then every 300 seconds by default. The Pi does not render page layouts or need the service's API keys.
- The older `main.py` / `renderer_service.py` are prototypes, not the active display path.

Keep the service on a trusted LAN: the image endpoint has no authentication. Do not expose port 8765 to the public internet. The older `config.json` / `main.py` prototype lists more page ideas; weather, surf, Wikipedia, and sky views are **not** part of the active rotation yet.

## Service (Docker host)

```sh
docker build -t daily-paper-service .
docker run --rm --name daily-paper-service -p 8765:8765 daily-paper-service
# In another terminal, test from the Docker host:
curl -f http://localhost:8765/api/next-image -o next.png
# Preview a specific live page without advancing the Pi's rotation:
curl -f http://localhost:8765/api/preview/news -o news.png
curl -f http://localhost:8765/api/preview/xkcd -o xkcd.png
# The original offline proof page is still available:
curl -f http://localhost:8765/api/preview/static -o static.png
```

The two live pages use public, keyless sources (`xkcd.com/info.0.json` and NPR's public RSS feed); no personal location or API key is needed. The service fetches on each request and caps downloaded bytes and comic image dimensions. Each `/api/next-image` request consumes one turn, even on failure; a failed feed returns 503, the Pi retains its previous image, and the next request tries the other page. Preview requests do not advance the rotation. The turn counter is in process memory and resets to xkcd on service restart; use one Uvicorn worker. No page data or credentials are stored on the Pi. For future location-based views, keep real API keys and location in a private ignored `.env` passed to Docker with `--env-file .env`; never commit it.

For an existing deployment, rebuild and restart the Docker container to get these pages, then migrate the Pi URL below. The endpoint still returns the same portrait PNG dimensions and rotation as the merged proof-of-life implementation, so no Pi firmware or code update is required for these pages.

**Port migration:** after rebuilding and starting the Docker service on port 8765, update the Pi's private .env to set `PAGE_SERVICE_URL=http://<DOCKER_HOST_LAN_IP>:8765` (preserve its other private settings), then restart `daily-paper` on the Pi. The Pi will keep its last image if the URL still points to the old port or the service is temporarily unreachable. Do not edit or commit the actual `.env` in this repository.

## Pi client

Attach the Pi Zero W to the Inky Impression's 40-pin header and install Pimoroni's Inky library using [their installation guide](https://learn.pimoroni.com/article/getting-started-with-inky-impression). In the Python environment with Inky and Pillow available, install the client's `.env` loader:

```sh
python -m pip install python-dotenv
cp .env.example .env
# Edit PAGE_SERVICE_URL in .env to the Docker host's LAN address.
# Set REFRESH_SECONDS=60 temporarily for one-minute testing; default is 300.
# DISPLAY_ROTATION=90 is the default; use 270 if the portrait is upside down.
python pi_display.py
```

Use `deploy/daily-paper.service.example` to start the client at boot: replace `YOUR_PI_USER` and the Python/repo paths with those on your Pi, copy it to `/etc/systemd/system/daily-paper.service`, then run `sudo systemctl daemon-reload` and `sudo systemctl enable --now daily-paper`. Check `journalctl -u daily-paper -f` for errors. The service waits for networking and the client retains the last displayed image when a fetch fails. On `SIGTERM` (including `systemctl stop daily-paper`) or Ctrl-C, the client finishes the current refresh and releases the Inky GPIO/SPI handles; the e-paper image remains on screen. Stop the systemd service before running another Inky script so the two processes do not compete for the same pins.

## Local verification without hardware

```sh
python -m pip install -r requirements-service.txt python-dotenv httpx
python -m unittest discover -s tests -v
python static_view.py --preview preview.png
```

The offline preview is generated on your development machine or Docker host, not on the Pi. The live page endpoint was exercised against the public feeds locally, but the new pages' color, orientation, and legibility still need an on-display check after deployment.
