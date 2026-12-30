import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from main import fetch_cleardarksky, fetch_weather_data


class PrivateLocationTests(unittest.TestCase):
    def test_sky_location_comes_from_environment(self):
        with patch.dict(os.environ, {"CLEARDARKSKY_LOCATION_ID": "test-location"}, clear=True):
            result = asyncio.run(fetch_cleardarksky())
        self.assertEqual(result["url"], "https://www.cleardarksky.com/c/test-location.gif?c=test-location")

    def test_weather_requires_configured_location_before_network_call(self):
        with patch.dict(os.environ, {"WEATHERAPI_KEY": "not-a-real-key"}, clear=True):
            with patch("main.httpx.AsyncClient", side_effect=AssertionError("network should not be called")):
                with self.assertRaises(HTTPException) as error:
                    asyncio.run(fetch_weather_data())
        self.assertIn("WEATHERAPI_LOCATION", error.exception.detail)
    def test_prototype_loads_ignored_env_file(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".env").write_text("CLEARDARKSKY_LOCATION_ID=test-private-location\n")
            env = os.environ.copy()
            env.pop("CLEARDARKSKY_LOCATION_ID", None)
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
            result = subprocess.run(
                [sys.executable, "-c", "import os, main; print(os.getenv('CLEARDARKSKY_LOCATION_ID'))"],
                cwd=folder, env=env, text=True, capture_output=True, check=True,
            )
        self.assertEqual(result.stdout.strip(), "test-private-location")


if __name__ == "__main__":
    unittest.main()
