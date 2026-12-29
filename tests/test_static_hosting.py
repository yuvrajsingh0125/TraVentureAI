import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

import backend.main as backend_main


class TestSingleOriginStaticHosting(unittest.TestCase):
    def test_serves_pwa_assets_sw_nocache_spa_fallback_and_blocks_traversal_and_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist_dir = Path(tmp) / "dist"
            assets_dir = dist_dir / "assets"
            assets_dir.mkdir(parents=True)
            (dist_dir / "index.html").write_text("<html><body>TraVenture SPA</body></html>", encoding="utf-8")
            (dist_dir / "sw.js").write_text("const CACHE_NAME='traventure-shell-v1';", encoding="utf-8")
            (dist_dir / "manifest.webmanifest").write_text('{"name":"TraVentureAI"}', encoding="utf-8")
            (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")
            (Path(tmp) / "secret.txt").write_text("top-secret", encoding="utf-8")

            with patch.dict(os.environ, {"FRONTEND_DIST_DIR": str(dist_dir)}):
                client = TestClient(backend_main.app)

                health = client.get("/health")
                self.assertEqual(health.status_code, 200)
                self.assertEqual(health.json().get("status"), "ok")

                root = client.get("/")
                self.assertEqual(root.status_code, 200)
                self.assertIn("TraVenture SPA", root.text)

                sw = client.get("/sw.js")
                self.assertEqual(sw.status_code, 200)
                self.assertIn("no-cache", sw.headers.get("cache-control", "").lower())

                manifest = client.get("/manifest.webmanifest")
                self.assertEqual(manifest.status_code, 200)

                asset = client.get("/assets/app.js")
                self.assertEqual(asset.status_code, 200)

                spa_route = client.get("/trips/demo-view")
                self.assertEqual(spa_route.status_code, 200)
                self.assertIn("TraVenture SPA", spa_route.text)

                unknown_api = client.get("/api/does-not-exist")
                self.assertEqual(unknown_api.status_code, 404)

                missing_asset = client.get("/assets/nonexistent.js")
                self.assertEqual(missing_asset.status_code, 404)

                normalized_path = client.get("/../secret.txt")
                self.assertNotIn("top-secret", normalized_path.text)

                encoded_traversal = client.get("/%2e%2e/secret.txt")
                self.assertEqual(encoded_traversal.status_code, 404)

                with self.assertRaises(HTTPException) as ctx:
                    backend_main.serve_spa_or_asset("../secret.txt")
                self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
