"""Associações com guias sintéticos. Nenhuma URL da lista é acessada."""

import gzip
import sys
import tempfile
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from associar_epg import main, process, transform
from canais_br import SOURCES, channel_key, load_catalog, read_channels

NOW = datetime(2026, 12, 17, 19, tzinfo=UTC)
GUIDE = b"""<tv>
<channel id="SporTV.3.br"><display-name>SporTV 3</display-name></channel>
<channel id="old"><display-name>Outro</display-name></channel>
<programme channel="old" start="20000101190000"/>
<programme channel="SporTV.3.br" start="20261217190000"/>
</tv>"""
CATALOG = {
    "sportv3": {"SporTV.3.br"}, "espn": {"ESPN.br"}, "espn2": {"ESPN.2.br"},
    "globo": {"Globo.br"}, "futura": {"one", "two"},
}
HEADER = "\ufeff#EXTM3U\r\n"
STREAM = "https://example.invalid/private-path\r\n"


def rewrite(line, **options):
    out = StringIO()
    stats = transform(StringIO(HEADER + line + "\r\n" + STREAM), out, CATALOG, **options)
    return out.getvalue(), stats


class CatalogTest(unittest.TestCase):
    def test_matching_preserves_numbers_region_and_plus(self):
        for suffix in (" HD", " SD", " H.265", " FHD H265", " 4K", " UHD", " HEVC"):
            self.assertEqual(channel_key("SporTV 3" + suffix), "sportv3")
        self.assertEqual(channel_key("Globo Ceará FHD"), "globoceara")
        self.assertNotEqual(channel_key("HBO+ HD"), channel_key("HBO HD"))
        self.assertNotEqual(channel_key("ESPN 2 H265"), channel_key("ESPN HD"))

    def test_only_active_ids_and_duplicate_across_sources_counts_once(self):
        calls = []

        def download(url, target):
            calls.append(url)
            target.write(gzip.compress(GUIDE))

        with patch("canais_br.download_gzip", download):
            self.assertEqual(load_catalog(NOW), {"sportv3": {"SporTV.3.br"}})
        self.assertEqual(calls, list(SOURCES))
        self.assertEqual(len(set(calls)), 2)

    def test_rejects_duplicate_ids_unsafe_attributes_and_oversized_guides(self):
        duplicate = GUIDE.replace(b"</tv>", b'<channel id="old"/></tv>')
        unsafe = GUIDE.replace(b"SporTV.3.br", b"x&quot;bad")
        for data in (duplicate, unsafe):
            with self.subTest(data=data), self.assertRaises(ValueError):
                list(read_channels(BytesIO(gzip.compress(data)), NOW))
        with patch("canais_br.MAX_GUIDE", len(GUIDE) - 1), self.assertRaisesRegex(ValueError, "limite"):
            list(read_channels(BytesIO(gzip.compress(GUIDE)), NOW))


class PlaylistTest(unittest.TestCase):
    def test_fill_missing_and_empty_ids_preserving_all_other_bytes_and_idempotence(self):
        for attr in ("", ' tvg-id=""'):
            other = ' group-title="Esportes, HD" tvg-name="SporTV 3",SporTV 3 H265'
            out, stats = rewrite("#EXTINF:-1" + attr + other)
            self.assertEqual(stats, {"associações": 1})
            expected = HEADER + '#EXTINF:-1 tvg-id="SporTV.3.br"' + other + "\r\n" + STREAM
            self.assertEqual(out, expected)
            again = StringIO()
            self.assertEqual(transform(StringIO(out), again, CATALOG), {"já associados": 1})
            self.assertEqual(again.getvalue(), expected)

    def test_preserve_ambiguous_regional_conflicting_and_unrecognized_entries(self):
        for line, reason in (
            ("#EXTINF:-1,Futura HD", "ambíguos"),
            ("#EXTINF:-1,Globo Ceará HD", "sem correspondência"),
            ('#EXTINF:-1 tvg-name="ESPN",ESPN 2', "nomes divergentes"),
            ('#EXTINF:-1 tvg-id="ESPN.br",ESPN 2', "IDs preservados"),
            ('#EXTINF:-1 tvg-id="" TVG-ID="",ESPN', "atributo duplicado"),
            ("#EXTINF:-1 tvg-id='test',ESPN", "formato não reconhecido"),
        ):
            with self.subTest(line=line):
                out, stats = rewrite(line, replace_unknown=True)
                self.assertEqual(out, HEADER + line + "\r\n" + STREAM)
                self.assertEqual(stats, {reason: 1})

    def test_replace_unknown_id_only_on_request(self):
        line = '#EXTINF:-1 tvg-id="external",SporTV 3 H265'
        self.assertEqual(rewrite(line)[0], HEADER + line + "\r\n" + STREAM)
        result, _ = rewrite(line, replace_unknown=True)
        self.assertEqual(result, HEADER + line.replace("external", "SporTV.3.br") + "\r\n" + STREAM)

    def test_source_urls_are_optional_and_never_overwrite_existing_sources(self):
        line = "#EXTINF:-1,ESPN 2"
        out, _ = rewrite(line, add_sources=True)
        self.assertTrue(out.startswith('\ufeff#EXTM3U x-tvg-url="' + ",".join(SOURCES) + '"\r\n'))
        self.assertIn('tvg-id="ESPN.2.br"', out)
        with self.assertRaisesRegex(ValueError, "fontes"):
            transform(StringIO(out), None, CATALOG, add_sources=True)

    def test_reject_hls_missing_headers_and_incomplete_entries_before_creating_copy(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            path = Path("entrada.m3u")
            for data in ("invalid", HEADER, HEADER + "#EXTINF:-1,ESPN\n",
                         HEADER + "#EXT-X-TARGETDURATION:6\n#EXTINF:6,ESPN\n" + STREAM):
                path.write_bytes(data.encode())
                with self.assertRaises(ValueError):
                    process(path, CATALOG, True)
                self.assertFalse(Path("privado").exists())

    def test_cli_dry_run_then_private_copy_without_logging_addresses(self):
        original = (HEADER + "#EXTINF:-1,ESPN HD\r\n#EXTVLCOPT:demo=1\r\n" + STREAM).encode()
        with (
            tempfile.TemporaryDirectory() as tmp, chdir(tmp),
            patch("associar_epg.load_catalog", return_value=CATALOG),
            patch.object(sys, "argv", ["associar_epg.py", "entrada.m3u"]),
            redirect_stdout(StringIO()) as output, redirect_stderr(output),
        ):
            path = Path("entrada.m3u")
            path.write_bytes(original)
            self.assertEqual(main(), 0)
            self.assertFalse(Path("privado").exists())
            sys.argv.append("--gerar")
            self.assertEqual(main(), 0)
            (dest,) = Path("privado").glob("*.m3u")
            self.assertEqual(dest.read_bytes(), original.replace(b"-1,", b'-1 tvg-id="ESPN.br",'))
            self.assertEqual(path.read_bytes(), original)
            self.assertNotIn("private-path", output.getvalue())
            self.assertNotIn("entrada.m3u", output.getvalue())
