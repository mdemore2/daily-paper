"""The Docker service and Pi URL example must agree on the non-default port."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ServicePortTests(unittest.TestCase):
    def test_service_and_client_examples_use_port_8765(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        client_example = (ROOT / ".env.example").read_text()
        readme = (ROOT / "README.md").read_text()
        self.assertIn("EXPOSE 8765", dockerfile)
        self.assertIn('"--port", "8765"', dockerfile)
        self.assertIn("PAGE_SERVICE_URL=http://YOUR_DOCKER_HOST_LAN_IP:8765", client_example)
        self.assertIn("-p 8765:8765", readme)
        self.assertIn("localhost:8765/api/next-image", readme)
        self.assertIn("update the Pi's private .env", readme)


if __name__ == "__main__":
    unittest.main()
