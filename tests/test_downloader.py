"""Testes sem acesso ao provedor. O servidor só escuta na interface local."""

import gzip
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from xml.parsers.expat import ExpatError

from config import EPG_CONFIG
from epg_downloader import EPGDownloader
from retention import local_candidates
from xmltv import compact_xml, validate_and_extract

START = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y%m%d%H%M%S +0000").encode()
XML = (
    b'<tv><channel id="a"><display-name>A</display-name></channel>'
    b'<programme channel="a" start="' + START + b'"><title>T</title></programme></tv>'
)
ARCHIVE = gzip.compress(XML)


class XmltvTest(unittest.TestCase):
    def test_only_structural_formatting_removed_even_across_blocks(self):
        content = (
            b'<title lang="pt">  A &amp; B  </title>\n   '
            b'<desc> x <b> y </b> z <![CDATA[   <tag>  ]]> </desc>'
        )
        data = XML.replace(b"<tv>", b"<tv>\n  <!-- note -->\n ").replace(
            b"<title>T</title>", b"\n   " + content + b"\n"
        )
        expected = XML.replace(b"<tv>", b"<tv><!-- note -->").replace(
            b"<title>T</title>", content.replace(b"\n   ", b"")
        )
        with patch("xmltv.BLOCK_SIZE", 7):
            guide = validate_and_extract(BytesIO(data), None, len(data))
            out = BytesIO()
            compact_xml(BytesIO(data), out, guide, len(expected))
            self.assertEqual(out.getvalue(), expected)
            with self.assertRaisesRegex(ValueError, "saída"):
                compact_xml(BytesIO(data), BytesIO(), guide, len(expected) - 1)
            with self.assertRaisesRegex(ValueError, "limite"):
                validate_and_extract(BytesIO(data), None, len(data) - 1)

    def test_preserve_inherited_space_mixed_content_and_direct_cdata(self):
        for data in (
            XML.replace(b"<tv>", b'<tv xml:space="preserve"> \n ').replace(b"<title>", b"  <title>"),
            XML.replace(b"<title>", b" \n <title>").replace(b"</programme>", b" x </programme>"),
            XML.replace(b"<title>", b" \n <![CDATA[  ]]> <title>"),
            XML.replace(b"<tv>", b"<tv> \n ").decode().encode("utf-16"),
        ):
            with self.subTest(content=data[:40]):
                guide = validate_and_extract(BytesIO(data), None, len(data))
                out = BytesIO()
                compact_xml(BytesIO(data), out, guide, len(data))
                self.assertEqual(out.getvalue(), data)

    def test_channel_references_and_repeated_identifiers(self):
        data = XML.replace(b"</tv>", b'<channel id="a"/></tv>')
        out = BytesIO()
        guide = validate_and_extract(BytesIO(data), out, len(data))
        self.assertEqual((guide.channels, guide.repeated_ids, guide.programmes), (1, 1, 1))
        self.assertEqual(out.getvalue(), data)
        for bad in (b'<programme channel="b"/>', b'<channel id=" "/>', b'<programme/>'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_and_extract(BytesIO(XML.replace(b"</tv>", bad + b"</tv>")), None, 1024)

    def test_current_programme_or_start_within_24_hours_in_utc(self):
        now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        for times, valid in (
            (b'start="20261217083000 -0300" stop="20261217093000 -0300"', True),
            (b'start="20261217120000"', True),
            (b'start="20261218115959 +0000"', True),
            (b'start="20261218120000 +0000"', False),
            (b'start="20261217110000" stop="20261217120000"', False),
            (b'start="20261217110000"', False),
            (b'start="20261217130000" stop="20261217120000"', False),
            (b'start="20260230000000"', False),
            (b'start="2026121712"', False),
            (b'', False),
        ):
            with self.subTest(times=times):
                data = (b'<tv><channel id="a"/><programme channel="a" start="invalid"/>'
                        b'<programme channel="a" ' + times + b'/></tv>')
                out = BytesIO()
                if valid:
                    validate_and_extract(BytesIO(data), out, len(data), now=now)
                    self.assertEqual(out.getvalue(), data)
                else:
                    with self.assertRaisesRegex(ValueError, "24 horas"):
                        validate_and_extract(BytesIO(data), out, len(data), now=now)

    def test_exact_limit_across_multiple_blocks(self):
        xml = XML.replace(b"<title>T", b"<title>" + b"x" * 140000)
        out = BytesIO()
        validate_and_extract(BytesIO(xml), out, len(xml))
        self.assertEqual(out.getvalue(), xml)

    def test_rejects_next_byte_before_writing_it(self):
        out = BytesIO()
        with self.assertRaisesRegex(ValueError, "limite"):
            validate_and_extract(BytesIO(XML), out, len(XML) - 1)
        self.assertLess(out.tell(), len(XML))

    def test_rejects_invalid_or_incomplete_feeds(self):
        for data in (
            b"",
            b"<tv>",
            b"<html/>",
            b"<tv/>",
            b'<tv><channel id="x"/></tv>',
            b'<tv><programme channel="x"/></tv>',
            b"<!DOCTYPE tv>" + XML,
            XML[:-5],
            XML + b"garbage",
        ):
            with self.subTest(data=data), self.assertRaises((ValueError, ExpatError)):
                validate_and_extract(BytesIO(data), BytesIO(), 1000)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls += 1
        if self.server.calls <= self.server.interruptions:
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.server.payload)))
            self.end_headers()
            self.wfile.write(self.server.payload[:140000])
            return
        self.send_response(self.server.status)
        if self.server.retry_after:
            self.send_header("Retry-After", self.server.retry_after)
        self.end_headers()
        self.wfile.write(self.server.payload)

    def log_message(self, *args):
        pass


class DownloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server.status = 200
        self.server.calls = 0
        self.server.interruptions = 0
        self.server.retry_after = None
        self.server.payload = ARCHIVE
        self.app = EPGDownloader()
        self.app.epg_url = f"http://127.0.0.1:{self.server.server_port}/guide.gz"
        self.app.output_dir = self.root / "epg_files"
        self.app.backup_dir = self.root / "backups"
        self.latest = self.app.output_dir / "epg_latest.xml"

    def test_cli_writes_matching_files_and_returns_nonzero_on_failure(self):
        def run():
            return subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import runpy, sys; from config import EPG_CONFIG; "
                        "EPG_CONFIG['url'] = sys.argv.pop(1); "
                        "runpy.run_module('epg_downloader', run_name='__main__')"
                    ),
                    self.app.epg_url,
                ],
                cwd=self.root,
                check=False,
                env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
                capture_output=True,
                timeout=15,
            )

        result = run()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(self.latest.read_bytes(), XML)
        (backup,) = self.app.backup_dir.glob("*.xml")
        self.assertEqual(backup.read_bytes(), XML)
        self.assertEqual((self.app.output_dir / (backup.name + ".gz")).read_bytes(), ARCHIVE)
        self.server.payload = gzip.compress(b"<html/>")
        self.assertEqual(run().returncode, 1)
        self.assertEqual(self.latest.read_bytes(), XML)

    def assert_preserved(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertLogs("epg_downloader", level="ERROR"):
            self.assertFalse(self.app.download_epg())
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(after, before)
        self.assertEqual(self.latest.read_bytes(), XML)

    @patch("epg_downloader.time.sleep")
    def test_invalid_download_leaves_previous_version_and_no_partial_files(self, sleep):
        self.assertTrue(self.app.download_epg())
        for status, data in (
            (503, ARCHIVE),
            (302, ARCHIVE),
            (200, ARCHIVE[:-4]),
            (200, b"invalid"),
            (200, gzip.compress(b"<tv>")),
            (200, gzip.compress(XML.replace(START, b"20000101000000 +0000"))),
        ):
            with self.subTest(status=status, payload=data[:10]):
                self.server.status, self.server.payload = status, data
                self.assert_preserved()
        self.assertEqual(self.server.calls, 9)
        self.assertEqual([c.args for c in sleep.call_args_list], [(2,), (4,)])

    @patch("epg_downloader.time.sleep")
    def test_interrupted_stream_restarts_without_old_bytes(self, sleep):
        self.server.interruptions = 1
        data = XML.replace(b"<title>T", b"<title>" + b"t" * 150000)
        self.server.payload = gzip.compress(data, compresslevel=0)
        with self.assertLogs("epg_downloader", level="WARNING"):
            self.assertTrue(self.app.download_epg())
        sleep.assert_called_once_with(2)
        self.assertEqual(self.server.calls, 2)
        self.assertEqual(self.latest.read_bytes(), data)
        (archive,) = self.app.output_dir.glob("*.gz")
        self.assertEqual(archive.read_bytes(), self.server.payload)

    @patch("epg_downloader.time.sleep")
    def test_rate_limit_respects_retry_after_and_aborts_long_wait(self, sleep):
        self.assertTrue(self.app.download_epg())
        self.server.status = 429
        self.server.retry_after = "12"
        self.assert_preserved()
        self.assertEqual([c.args for c in sleep.call_args_list], [(12,), (12,)])
        sleep.reset_mock()
        self.server.retry_after = "120"
        self.assert_preserved()
        self.assertEqual(self.server.calls, 5)
        sleep.assert_not_called()

    def test_gzip_limit(self):
        with patch.dict(EPG_CONFIG, max_gzip_bytes=len(ARCHIVE)):
            self.assertTrue(self.app.download_epg())
        with patch.dict(EPG_CONFIG, max_gzip_bytes=len(ARCHIVE) - 1):
            self.assert_preserved()

    def test_rollback_if_publication_or_backup_fails(self):
        self.assertTrue(self.app.download_epg())
        self.server.payload = gzip.compress(XML.replace(b">T<", b">new<"))
        for target in ("epg_downloader.os.replace", "epg_downloader.shutil.copyfileobj"):
            with self.subTest(target=target), patch(target, side_effect=OSError("failure")):
                self.assert_preserved()

    def test_name_collision_never_truncates_existing_files(self):
        with patch("epg_downloader.datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 17, tzinfo=UTC)
            self.assertTrue(self.app.download_epg())
            self.server.payload = ARCHIVE[:15]
            self.assert_preserved()

    def test_compact_archive_matches_xml_and_backup_and_limit_failure_rolls_back(self):
        data = XML.replace(b"<title>", b"\n  <title>")
        self.server.payload = gzip.compress(data)
        with patch("epg_downloader.RELEASE_LIMIT_BYTES", len(XML) + 1):
            self.assertTrue(self.app.download_epg(compact=True))
        self.assertEqual(self.latest.read_bytes(), XML)
        self.assertEqual(gzip.decompress(self.app.archive.read_bytes()), XML)
        self.assertEqual((self.app.backup_dir / self.app.xml.name).read_bytes(), XML)
        self.assertEqual(self.app.guide.input_bytes, len(data))
        with patch("epg_downloader.RELEASE_LIMIT_BYTES", len(XML)), self.assertLogs(level="ERROR"):
            self.assertFalse(self.app.download_epg(compact=True))
        self.assertEqual(self.latest.read_bytes(), XML)
        self.assertEqual(list(self.app.output_dir.glob("*.gz")), [self.app.archive])

    def test_invalid_optimized_output_or_changed_counts_preserve_active_version(self):
        self.assertTrue(self.app.download_epg())
        extra = XML.replace(b"</tv>", b'<channel id="extra"/></tv>')
        for broken in (XML[:-5], extra, XML.replace(START, b"20000101000000 +0000")):
            with (
                self.subTest(size=len(broken)),
                patch(
                    "epg_downloader.compact_xml",
                    side_effect=lambda src, dst, guide, limit, data=broken: dst.write(data),
                ),
                self.assertLogs(level="ERROR"),
            ):
                self.assertFalse(self.app.download_epg(compact=True))
                self.assertEqual(self.latest.read_bytes(), XML)
                self.assertEqual(list(self.app.output_dir.glob("*.gz")), [self.app.archive])

    def test_retention_only_lists_old_complete_groups_except_latest_and_recovery(self):
        for i in range(3):
            self.assertTrue(self.app.download_epg())
            if i == 0:
                oldest = self.app.xml
        other = self.app.output_dir / "other.xml"
        other.write_bytes(b"keep")
        for path in self.root.rglob("*.xml*"):
            os.utime(path, (1, 1))
        folders = self.app.output_dir, self.app.backup_dir
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(local_candidates(*folders, 1), [(oldest.name, 2 * len(XML) + len(ARCHIVE))])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        os.utime(self.app.backup_dir / oldest.name, None)
        self.assertEqual(local_candidates(*folders, 1), [])
        self.assertEqual(self.latest.read_bytes(), XML)
        self.assertEqual(other.read_bytes(), b"keep")
        with self.assertRaises(ValueError):
            local_candidates(*folders, -1)
