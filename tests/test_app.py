import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as app_module
from scraper import CSV_COLUMNS


class DashboardRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.temp_dir.name) / "products.csv"
        self.file_patch = patch.object(app_module, "DATA_FILE", self.data_file)
        self.file_patch.start()
        self.addCleanup(self.file_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)
        app_module.app.config.update(TESTING=True)
        self.client = app_module.app.test_client()

    def test_dashboard_and_empty_data(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        response = self.client.get("/api/data")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["rows"], [])

    def test_upload_and_download_csv(self):
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerow({CSV_COLUMNS[0]: "Example Tee"})
        response = self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(output.getvalue().encode()), "products.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["total"], 1)
        self.assertEqual(self.client.get("/api/data").json["rows"][0][CSV_COLUMNS[0]], "Example Tee")
        download = self.client.get("/download")
        self.assertEqual(download.status_code, 200)
        download.close()

    def test_scrape_rejects_external_hosts(self):
        response = self.client.post(
            "/api/scrape",
            json={"url": "https://example.com/", "limit": 1},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Only myntra.com", response.json["error"])


if __name__ == "__main__":
    unittest.main()
