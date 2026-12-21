# Daily Paper

Home e-paper display for a 13.3-inch Pimoroni Inky Impression on a Raspberry Pi Zero 2 W.

## First milestone: a static screen

`static_view.py` draws one offline proof-of-life page and refreshes the display once. It does **not** call the FastAPI service or cycle views yet. The existing `main.py` and `renderer_service.py` are prototypes for future work; `renderer_service.py` does not currently run.

### Preview without a Pi

Install Pillow in your Python environment, then:

```sh
python static_view.py --preview preview.png
python -m unittest discover -s tests -v
```

The preview is a 1600×1200 PNG. The preview command does not import `inky` or access hardware.

### Show it on the Pi

Attach the Pi Zero 2 W to the Inky Impression's 40-pin header and set up the Pimoroni Inky Python library using [Pimoroni's installation guide](https://learn.pimoroni.com/article/getting-started-with-inky-impression). Activate the Python environment in which Inky and Pillow are installed. From this repo:

```sh
python static_view.py
```

The script auto-detects the panel, renders at its reported resolution, and calls `set_image()` then `show()` once. It has not been tested against Mark's physical display yet.

For later data-driven views, keep API keys and location data in a local `.env` file. `.env` is git-ignored; do not commit it. The static page requires neither keys nor location settings.
