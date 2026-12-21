import asyncio
import json
import httpx
from config import config # Assuming config.json is imported as a Python object
# NOTE: We assume 'inky' is available and properly configured for the display hardware.
# For this simulation, we use placeholders for the actual Inky display logic.
try:
    from inky import InkyDevice, DisplayConfig
except ImportError:
    print("ERROR: 'inky' library not found. Please ensure it is installed: pip install inky")
    exit(1)

CONFIG_FILE = 'config.json'
API_BASE_URL = 'http://127.0.0.1:8000' # Assuming FastAPI runs on default host/port

def load_config(file_path):
    """Loads the configuration from the JSON file."""
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: Configuration file not found at {file_path}")
        exit(1)
    except json.JSONDecodeError:
        print(f"Error: Could not parse JSON from {file_path}")
        exit(1)

def initialize_inky_display(config):
    """Initializes and returns the E-Ink display device object."""
    print("Initializing E-Ink display...")
    try:
        # Placeholder: Replace with actual device initialization based on Pimoroni/inky docs
        device = InkyDevice(config['device_type'])
        # device.initialize()
        print("E-Ink display initialized successfully (simulated).")
        return device
    except Exception as e:
        print(f"Failed to initialize E-Ink display: {e}")
        exit(1)

async def fetch_next_page_data(api_url):
    """Calls the FastAPI backend to get the data and page name for the next cycle."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(f"{api_url}/api/next_page")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            print(f"API Error: Received HTTP status {e.response.status_code}. Detail: {e.response.text}")
            return None
        except httpx.RequestError as e:
            print(f"Network Error: Could not connect to API at {api_url}. Error: {e}")
            return None

def render_page_to_ink_format(page_data, page_name):
    """
    Renders the JSON data into the specific E-Ink image/data format.
    This function is the core integration point with the 'inky' library.
    """
    print(f"--- Rendering Page: {page_name} ---")

    # Placeholder logic for different page types
    if page_name == "xkcd":
        data = page_data.get('content', {})
        url = data.get('url')
        # In a real scenario: download image from URL, process it, and convert to E-Ink bitmap format.
        print(f"Rendering XKCD comic from URL: {url}")
        # return inky.render_image_data(url)
        return "IMAGE_DATA_XKCD"

    elif page_name == "news":
        headlines = page_data.get('content', [])
        # In a real scenario: format headlines into fixed-width text or simple graphic elements.
        text = "\\n".join([f"- {h['headline']} ({h['link']})" for h in headlines])
        print(f"Rendering {len(headlines)} news headlines.")
        # return inky.render_text(text)
        return "TEXT_DATA_NEWS"

    elif page_name == "surf":
        data = page_data.get('content', {})
        # In a real scenario: create a dashboard layout using Inky components
        print(f"Rendering Surf Report: Condition='{data.get('condition')}', Rating={data.get('rating_num')}")
        # return inky.render_dashboard(data)
        return "DASHBOARD_DATA_SURF"

    else: # Generic/Default case
        title = page_data.get('title', 'Page')
        content = page_data.get('content', {}).get('message', 'No content available.')
        print(f"Rendering static page: {title}")
        return f"TEXT_DATA_{title.upper()}"


async def main():
    """Main loop for the E-Ink display service."""
    config = load_config(CONFIG_FILE)
    inky = initialize_inky_display(config['display'])

    refresh_interval = config['display']['refresh_interval_seconds']
    print(f"Starting display service. Refresh interval set to {refresh_interval} seconds.")

    while True:
        print("\n[STATUS] Attempting to fetch next page data...")
        page_data_response = await fetch_next_page_data(API_BASE_URL)

        if page_data_response:
            page_name = page_data_response['page_name']
            page_data = page_data_response['data']

            # Render the content for the display
            display_content = render_page_to_ink_format(page_data, page_name)

            # --- E-Ink Update Logic ---
            # Placeholder: This is where the actual hardware command to update the screen goes.
            print(f"[SUCCESS] Content rendered successfully: {display_content}. Sending to display...")
            # inky.display_update(display_content)
            # inky.power_down()

        else:
            print("[WARNING] Failed to retrieve page data. Retrying in interval...")

        print(f"[STATUS] Waiting for {refresh_interval} seconds...")
        await asyncio.sleep(refresh_interval)

if __name__ == "__main__":
    # Since this service depends on the FastAPI server being up, a warning is appropriate.
    print("="*50)
    print("!!! CRITICAL: Ensure the FastAPI server (main.py) is running on port 8000 before running this service. !!!")
    print("="*50)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nService stopped by user.")
        # inky.shutdown() # Clean up hardware connection
