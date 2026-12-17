"""Limites de publicação e acompanhamento de releases sem acessar o GitHub."""

import unittest
from datetime import UTC, datetime, timedelta

from config import RELEASE_LIMIT_BYTES
from monitor_epg import check_release, size_report


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        self.release = {
            "published_at": "2026-12-16T00:00:01Z",
            "assets": [
                {"name": "epg_latest.xml", "state": "uploaded", "size": 1024},
                {"name": "guide.xml.gz", "state": "uploaded", "size": 260},
            ],
        }

    def test_size_warning_and_hard_limit(self):
        threshold = (90 * RELEASE_LIMIT_BYTES + 99) // 100
        critical = (95 * RELEASE_LIMIT_BYTES + 99) // 100
        self.assertTrue(size_report(threshold - 1).startswith("XML com "))
        self.assertTrue(size_report(threshold).startswith("::warning"))
        self.assertNotIn("crítico", size_report(critical - 1))
        self.assertIn("crítico", size_report(critical))
        self.assertTrue(size_report(RELEASE_LIMIT_BYTES - 1).startswith("::warning"))
        for size in (0, RELEASE_LIMIT_BYTES):
            with self.assertRaises(ValueError):
                size_report(size)

    def test_release_age_rejects_36_hours_and_future(self):
        self.assertIn("1024 bytes", check_release(self.release, self.now))
        with self.assertRaisesRegex(ValueError, "sem publicação"):
            check_release(self.release, self.now + timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, "futura"):
            check_release(self.release, self.now - timedelta(days=2))

    def test_incomplete_or_empty_upload_rejected(self):
        for asset in self.release["assets"]:
            with self.subTest(name=asset["name"]):
                asset["state"] = "starter"
                with self.assertRaisesRegex(ValueError, "incompleto"):
                    check_release(self.release, self.now)
                asset["state"] = "uploaded"
                original = asset["size"]
                asset["size"] = 0
                with self.assertRaisesRegex(ValueError, "incompleto"):
                    check_release(self.release, self.now)
                asset["size"] = original
