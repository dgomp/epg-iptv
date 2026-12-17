"""Contratos de publicação, monitor e retenção sem escrever no GitHub."""

import gzip
import json
import os
import tempfile
import unittest
from contextlib import chdir
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from monitor_epg import CHECK, GZIP, XML, check_release, identity, read_check
from publish_epg import Releases, describe, main, record_check, update_release
from retention import release_candidates


class PublicationTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(tmp))
        self.enterContext(patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "example/guide", "GH_TOKEN": "",
            "GITHUB_RUN_NUMBER": "9", "GITHUB_SHA": "a" * 40, "EPG_PUBLICATION": "",
        }))
        self.now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        self.app = SimpleNamespace(xml=Path("guide.xml"), archive=Path("guide.xml.gz"))
        self.app.xml.write_bytes(b"guide")
        self.app.archive.write_bytes(gzip.compress(b"guide"))
        self.release = {
            "tag_name": "epg-9", "draft": False, "prerelease": False,
            "published_at": "2026-12-14T12:00:00Z",
            "assets": [
                {**describe(self.app.xml, XML), "state": "uploaded"},
                {**describe(self.app.archive, GZIP), "state": "uploaded"},
            ],
        }
        self.guide = SimpleNamespace(input_bytes=8, channels=1, repeated_ids=0, programmes=2)

    def test_default_preview_never_opens_publication_or_refreshes_status(self):
        with patch("publish_epg.EPGDownloader") as factory, patch("publish_epg.Releases") as api:
            factory.return_value.xml = self.app.xml
            self.assertEqual(main(), 0)
            factory.return_value.download_epg.assert_called_once_with(compact=True)
            api.assert_not_called()
            self.assertFalse(CHECK.exists())
            self.assertFalse(Path("epg_status.txt").exists())

    def test_duplicate_refreshes_check_for_same_pair_without_new_release(self):
        api = Mock()
        api.latest.return_value = self.release
        self.assertEqual(update_release(api, self.app, None), (self.release, False))
        record_check(self.release, self.guide, False, self.now)
        check = read_check()
        self.assertEqual(check["release"], identity(self.release))
        self.assertEqual(check["checked_at"], self.now.isoformat())
        status = Path("epg_status.txt").read_text(encoding="utf-8")
        self.assertIn("Economia: 3 bytes", status)
        self.assertIn("release mantida", status)
        self.app.archive.write_bytes(gzip.compress(b"guide", mtime=1))
        self.assertEqual(update_release(api, self.app, check), (self.release, False))
        api.publish.assert_not_called()
        self.assertIn("5 bytes", check_release(self.release, self.now, check))
        with self.assertRaisesRegex(ValueError, "sem verificação"):
            check_release(self.release, self.now + timedelta(hours=36), check)
        for delta in (-100, 1):
            with self.assertRaisesRegex(ValueError, "inconsistente"):
                check_release(self.release, self.now, {**check, "checked_at": (
                    self.now + timedelta(hours=delta)
                ).isoformat()})

    def test_changed_or_missing_digest_cannot_refresh_record(self):
        api = Mock()
        api.latest.return_value = self.release
        check = {"release": identity(self.release), "checked_at": self.now.isoformat()}
        for value in ("sha256:" + "b" * 64, None):
            self.release["assets"][1]["digest"] = value
            with self.assertRaises(ValueError):
                update_release(api, self.app, check)
            with self.assertRaises(ValueError):
                check_release(self.release, self.now, check)
        api.publish.assert_not_called()
        CHECK.write_text("null", encoding="utf-8")
        with self.assertRaises(ValueError):
            read_check()

    def test_draft_uploads_exact_pair_before_promotion_and_checks_latest(self):
        api = Releases()
        calls = []
        previous = deepcopy(self.release)
        previous["assets"][0]["digest"] = "sha256:" + "c" * 64
        responses = iter([[previous], previous, {"id": 13}, {}, {}, self.release, {}, self.release])

        def request(method, url, **kwargs):
            if "data" in kwargs:
                kwargs["data"] = kwargs["data"].read()
            calls.append((method, url, kwargs))
            return next(responses)

        api.request = request
        self.assertEqual(update_release(api, self.app, None), (self.release, True))
        self.assertEqual([c[0] for c in calls], ["GET", "GET", "POST", "POST", "POST", "GET", "PATCH", "GET"])
        self.assertIs(calls[2][2]["json"]["draft"], True)
        self.assertEqual(calls[2][2]["json"]["tag_name"], "epg-9")
        for (_, url, params), path, name in zip(calls[3:5], (self.app.xml, self.app.archive), (XML, GZIP)):
            self.assertEqual(url, api.upload + "/13/assets")
            self.assertEqual(params["params"]["name"], name)
            self.assertEqual(params["data"], path.read_bytes())
        self.assertEqual(calls[5][1], api.api + "/13")
        self.assertEqual(calls[6][2]["json"], {"draft": False, "make_latest": "true"})
        self.assertEqual(calls[7][1], api.api + "/latest")

    def test_bad_draft_never_promoted_and_http_errors_do_not_mean_first_release(self):
        api = Releases()
        self.release["assets"][0]["size"] += 1
        with (
            patch.object(api.session, "request", return_value=Mock(status_code=403)),
            self.assertRaisesRegex(ValueError, "403"),
        ):
            api.latest()
        # Uma promoção indevida precisa alcançar a asserção que proíbe PATCH.
        api.request = Mock(side_effect=[[], {"id": 13}, {}, {}, self.release, {}, self.release])
        with self.assertRaisesRegex(ValueError, "Rascunho"):
            update_release(api, self.app, None)
        self.assertNotIn("PATCH", [c.args[0] for c in api.request.call_args_list])

    def test_stale_download_cannot_reach_duplicate_check_in_original_mode(self):
        with (
            patch.dict(os.environ, EPG_PUBLICATION="original"),
            patch("publish_epg.EPGDownloader") as factory,
            patch("publish_epg.Releases") as api,
        ):
            factory.return_value.download_epg.return_value = False
            self.assertEqual(main(), 1)
            factory.return_value.download_epg.assert_called_once_with(compact=False)
            api.assert_not_called()
            self.assertFalse(CHECK.exists())

    def test_changed_latest_after_promotion_fails_without_status(self):
        api = Releases()
        other = {**self.release, "tag_name": "epg-10"}
        api.request = Mock(side_effect=[[], {"id": 13}, {}, {}, self.release, {}, other])
        with self.assertRaisesRegex(ValueError, "latest"):
            update_release(api, self.app, None)
        self.assertFalse(CHECK.exists())

    def test_simulation_protects_latest_history_and_nonstandard_releases(self):
        releases = [
            {**deepcopy(self.release), "tag_name": f"epg-{n}", "published_at": f"2026-12-0{n}T12:00:00Z"}
            for n in range(1, 9)
        ]
        releases[3]["draft"] = True
        releases[4]["prerelease"] = True
        releases[5]["assets"].append({"name": "notes"})
        releases[6]["assets"][1]["name"] = "unrelated.xml.gz"
        before = json.dumps(releases)
        self.assertEqual(release_candidates(releases, "epg-1", 1, ["epg-2"]),
                         [("epg-3", 5 + self.app.archive.stat().st_size)])
        self.assertEqual(json.dumps(releases), before)
        for latest, keep, protected in (("unknown", 1, []), ("epg-1", 0, []), ("epg-1", 1, ["missing"])):
            with self.assertRaises(ValueError):
                release_candidates(releases, latest, keep, protected)
