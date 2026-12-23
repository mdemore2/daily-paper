from fastapi import FastAPI, HTTPException
import httpx
import asyncio
import os
from dotenv import load_dotenv
import xml.etree.ElementTree as ET
from datetime import date, datetime
import json

load_dotenv(dotenv_path=".env")

app = FastAPI(title="EInk Dashboard API")

# --- State Management ---
# We start at 'home' so the first call to /api/next_page moves to XKCD
PAGE_ORDER = ["home", "xkcd", "news", "surf", "weather", "wikipedia", "cleardarksky", "info"]
current_page_index = 0

def get_current_page_name():
    """Returns the name of the page currently being displayed."""
    return PAGE_ORDER[current_page_index]

def advance_page():
    """Advances to the next page in the cycle."""
    global current_page_index
    current_page_index = (current_page_index + 1) % len(PAGE_ORDER)
    return get_current_page_name()

# --- Data Fetching Functions (Using External APIs) ---

async def fetch_xkcd():
    """Fetches today's XKCD comic from a public endpoint."""
    async with httpx.AsyncClient() as client:
        # Use the specific JSON endpoint for metadata/image URL
        response = await client.get("https://xkcd.com/info.0.json")
        response.raise_for_status()
        data = response.json()
        return {"url": data.get("img"), "title": data.get("title")}

async def fetch_npr_news():
    """Fetches top NPR headlines from an RSS feed."""
    rss_url = "https://feeds.npr.org/1001/rss.xml"
    async with httpx.AsyncClient() as client:
        response = await client.get(rss_url)
        response.raise_for_status()
        
        root = ET.fromstring(response.text)
        headlines = []
        for item in root.findall('./channel/item'):
            headline_element = item.find('title')
            link_element = item.find('link')
            if headline_element is not None and link_element is not None:
                headlines.append({
                    "headline": headline_element.text,
                    "link": link_element.text
                })
        return headlines

async def fetch_tide_surf():
    """Fetches tide and surf data from Surfline using multiple endpoints."""
    spot_id = os.getenv('SURFLINE_SPOT_ID')
    buoy_id = os.getenv('SURFLINE_BUOY_ID')

    if not spot_id or not buoy_id:
        raise HTTPException(status_code=500, detail="SURFLINE_SPOT_ID or SURFLINE_BUOY_ID not configured in .env")

    surf_dict = {}
    time_index = datetime.now().hour

    async with httpx.AsyncClient() as client:
        # 1. Conditions
        conditionUrl = f"https://services.surfline.com/kbyg/regions/forecasts/conditions?spotId={spot_id}&days=1"
        resp = await client.get(conditionUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['condition'] = data['data']['conditions'][0]['headline']

        # 2. Waves
        wavesUrl = f"https://services.surfline.com/kbyg/spots/forecasts/surf?spotId={spot_id}&units[waveHeight]=FT&days=1"
        resp = await client.get(wavesUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['waves_min'] = data['data']['surf'][time_index]['surf']['min']
        surf_dict['waves_max'] = data['data']['surf'][time_index]['surf']['max']
        surf_dict['waves_desc'] = data['data']['surf'][time_index]['surf']['humanRelation']

        # 3. Rating
        ratingUrl = f"https://services.surfline.com/kbyg/spots/forecasts/rating?spotId={spot_id}&days=1"
        resp = await client.get(ratingUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['rating_num'] = data['data']['rating'][time_index]['rating']['value']
        surf_dict['rating_desc'] = data['data']['rating'][time_index]['rating']['key']

        # 4. Wind
        windUrl = f"https://services.surfline.com/kbyg/spots/forecasts/wind?spotId={spot_id}&days=1&units%5BwindSpeed%5D=KTS"
        resp = await client.get(windUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['wind_speed'] = data['data']['wind'][time_index]['speed']
        surf_dict['wind_dir'] = data['data']['wind'][time_index]['directionType']

        # 5. Tides
        tidesUrl = f"https://services.surfline.com/kbyg/spots/forecasts/tides?spotId={spot_id}&days=1&units%5BtideHeight%5D=FT"
        resp = await client.get(tidesUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['tide_state'] = data['data']['tides'][time_index]['type']
        surf_dict['tide_ht'] = data['data']['tides'][time_index]['height']

        # 6. Water Temp (Buoy Report)
        buoyUrl = f"https://services.surfline.com/kbyg/buoys/report/{buoy_id}?days=1"
        resp = await client.get(buoyUrl)
        resp.raise_for_status()
        data = resp.json()
        surf_dict['water_temp'] = data['data'][0]['waterTemperature'] #buoy endpoint returns most recent first
        
        return surf_dict

async def fetch_weather_data():
    """Fetches weather forecast from WeatherAPI."""
    wx_key = os.getenv("WEATHERAPI_KEY")
    location = os.getenv("WEATHERAPI_LOCATION")

    if not wx_key or not location:
        raise HTTPException(status_code=500, detail="WEATHERAPI_KEY or WEATHERAPI_LOCATION not found in .env")

    url = "https://api.weatherapi.com/v1/forecast.json"

    async with httpx.AsyncClient() as client:
        response = await client.get(url, params={"key": wx_key, "q": location, "days": 2, "aqi": "no", "alerts": "no"})
        response.raise_for_status()
        data = response.json()
        
        # Extracting primary daily forecast data for simplicity
        forecast = data.get("forecast", {}).get("forecastday", [{}])[0]
        return {
            "temp_c": forecast.get("day", {}).get("maxtemp_c"),
            "condition": forecast.get("day", {}).get("condition", {}).get("text")
        }

async def fetch_wikipedia():
    """Fetches today's featured Wikipedia article."""
    today = date.today()
    # Format: YYYY/MM/DD
    date_str = f"{today.year}/{today.month:02d}/{today.day:02d}"
    url = f"https://api.wikimedia.org/feed/v1/wikipedia/en/featured/{date_str}"
    async with httpx.AsyncClient() as client:
        response = await client.get(url)
        response.raise_for_status()
        data = response.json()
        # Assuming the article title/link is in the first item of the 'featured' list
        if data and data.get('featured'):
            article = data['featured'][0]
            return {"title": article.get("title"), "link": article.get("url")}
        return {"title": "No Article Found", "link": "#"}

async def fetch_cleardarksky():
    """Fetches the CleardarkSky GIF for a specific location."""
    location_id = os.getenv("CLEARDARKSKY_LOCATION_ID")
    if not location_id:
        raise HTTPException(status_code=500, detail="CLEARDARKSKY_LOCATION_ID not found in .env")
    url = f"https://www.cleardarksky.com/c/{location_id}.gif?c={location_id}"
    # For an image, we just return the URL to be displayed
    return {"url": url, "title": "Night Sky View"}


# --- Configuration Management ---
def load_config():
    """Loads the application configuration from config.json."""
    try:
        with open('config.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Configuration file not found.")

def save_config(config):
    """Writes the current application configuration back to config.json."""
    with open('config.json', 'w') as f:
        json.dump(config, f, indent=2)
    print("Configuration saved successfully.")

@app.get("/")
def read_root():
    return {"message": "API operational. Use /api/next_page to cycle."}


@app.post("/api/add_page")
async def add_new_page(page_name: str, data_source: str, custom_data: dict = None):
    """
    Adds a new page definition to the configuration and updates the page order.
    data_source can be 'static' or 'api'.
    """
    if page_name in load_config().get('pages', {}):
        raise HTTPException(status_code=400, detail=f"Page '{page_name}' already exists.")

    config = load_config()
    pages = config.get('pages', {})

    if data_source == 'api':
        # For API sourced pages, we default to using the cycling endpoint
        page_definition = {
            "title": f"New Page: {page_name}",
            "data_source": "api",
            "api_endpoint": "/api/next_page"
        }
    elif data_source == 'static':
        # For static pages, we save custom content data
        if not custom_data:
             raise HTTPException(status_code=400, detail="Static pages require custom data.")
        page_definition = {
            "title": page_name.replace("_", " ").title(),
            "data_source": "static",
            "content_data": custom_data
        }
    else:
        raise HTTPException(status_code=400, detail="Invalid data_source. Must be 'static' or 'api'.")

    # Add to pages definition
    pages[page_name] = page_definition

    # Add to the cycle order (append to the end)
    config['page_order'].append(page_name)

    save_config(config)
    return {"message": f"Page '{page_name}' added and cycle updated successfully.", "new_order": config['page_order']}


@app.get("/api/next_page")
async def get_next_page_data():
    """
    Advances the page state, fetches the data for the new page, and returns it.
    """
    global current_page_index
    
    # 1. Advance the page *before* fetching/returning data
    next_page_name = advance_page()
    
    page_data = {}
    
    try:
        # 2. Fetch data based on the next page name
        if next_page_name == "home":
            page_data = {"title": "Welcome", "content": "Ready to start the loop."}
        elif next_page_name == "xkcd":
            data = await fetch_xkcd()
            page_data = {"title": "XKCD Comic", "content": data}
        elif next_page_name == "news":
            data = await fetch_npr_news()
            page_data = {"title": "NPR News", "content": data}
        elif next_page_name == "surf":
            data = await fetch_tide_surf()
            page_data = {"title": "Tide & Surf", "content": data}
        elif next_page_name == "weather":
            data = await fetch_weather_data()
            page_data = {"title": "Weather & Moon", "content": data}
        elif next_page_name == "wikipedia":
            data = await fetch_wikipedia()
            page_data = {"title": "Featured Wiki Article", "content": data}
        elif next_page_name == "cleardarksky":
            data = await fetch_cleardarksky()
            page_data = {"title": "Night Sky View", "content": data}
        else: # "info"
            page_data = {"title": "Info", "content": "This is an extensible page."}

        # 3. Return successful response
        return {
            "page_name": next_page_name,
            "data": page_data
        }
        
    except HTTPException as e:
        # Re-raise specific HTTP errors
        raise e
    except Exception as e:
        # 4. Handle failures
        print(f"CRITICAL ERROR fetching page {next_page_name}: {e}")
        # Standard error response for E-Ink fallback
        raise HTTPException(status_code=503, detail=f"Service Unavailable: {next_page_name} failed.")