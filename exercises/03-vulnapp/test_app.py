import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class RecordAccessTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = patch.object(app, "DB", Path(folder.name) / "test.db")
        database.start()
        self.addCleanup(database.stop)
        app.init_db()
        self.client = app.app.test_client()

    def test_anonymous(self):
        self.assertEqual(self.client.get("/api/records").status_code, 401)
        self.assertEqual(self.client.get("/records/1").location, "/login")

    def test_access(self):
        for user, ids in (("tanaka", [1, 2]), ("suzuki", [3, 4, 6]),
                          ("admin", [1, 2, 3, 4, 5, 6])):
            with self.subTest(user=user):
                response = self.client.post("/login", data={
                    "username": user, "password": user + "123"
                }, follow_redirects=True)
                self.assertIn("loadRecords()", response.get_data(as_text=True))
                rows = self.client.get("/api/records").get_json()
                self.assertEqual([row["id"] for row in rows], ids)
                for rid in range(1, 8):
                    detail = self.client.get(f"/records/{rid}")
                    self.assertEqual(detail.status_code, 200 if rid in ids else 404)
                self.client.get("/logout")
