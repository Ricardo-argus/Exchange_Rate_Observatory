import unittest
from fastapi.testclient import TestClient
from backend.main import app

# Tests for frontend cache behavior, ensuring proper cache control headers and asset URL versioning
class FrontendCacheTests(unittest.TestCase):
    def test_frontend_responses_require_revalidation(self):
        client = TestClient(app)
        for path in ("/", "/historico", "/exportacao", "/static/JS/cotacoes.js", "/static/css/style.css"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-cache")

        response = client.get("/static/JS/cotacoes.js")
        cached = client.get(
            "/static/JS/cotacoes.js", headers={"If-None-Match": response.headers["etag"]}
        )
        self.assertEqual(cached.status_code, 304)
        self.assertEqual(cached.headers["cache-control"], "no-cache")

    # Test that the frontend pipeline uses new asset URLs with versioning query parameters
    def test_pipeline_uses_new_asset_urls(self):
        response = TestClient(app).get("/")
        self.assertIn("/static/JS/cotacoes.js?v=currency-dropdown", response.text)
        self.assertIn("/static/css/style.css?v=currency-dropdown", response.text)


if __name__ == "__main__":
    unittest.main()
