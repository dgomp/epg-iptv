"""Catálogo brasileiro para correspondências exatas de canais com programação."""

import gzip
import re
import tempfile
import unicodedata
from collections import defaultdict
from datetime import timedelta
from io import BytesIO
from xml.etree import ElementTree

from epg_downloader import download_gzip
from xmltv import covers_window, validate_and_extract

SOURCES = (
    "https://epgshare01.online/epgshare01/epg_ripper_BR2.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_BR1.xml.gz",
)
MAX_GUIDE = 16 * 1024**2
QUALITY = re.compile(r"(?:\s+(?:fhd|uhd|hd|sd|4k|h\.?26[45]|hevc|1080p|720p))+$")


def channel_key(name):
    """Descarta só sufixos técnicos. Preserva região, números e sinais como +."""
    name = unicodedata.normalize("NFD", name.casefold())
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = QUALITY.sub("", " ".join(name.split()))
    return name.replace(" ", "")


def read_channels(archive, now):
    xml = BytesIO()
    with gzip.GzipFile(fileobj=archive, mode="rb") as source:
        guide = validate_and_extract(source, xml, MAX_GUIDE, now=now)
    if guide.repeated_ids:
        raise ValueError("IDs duplicados na grade brasileira")
    root = ElementTree.fromstring(xml.getvalue())
    horizon = now + timedelta(hours=24)
    active = {
        programme.get("channel") for programme in root.findall("programme")
        if covers_window(programme.attrib, now, horizon)
    }
    for channel in root.findall("channel"):
        key = channel.get("id")
        if key not in active:
            continue
        if not key.isprintable() or any(c in key for c in '"\\'):
            raise ValueError("Identificador de canal incompatível com a playlist")
        for name in channel.findall("display-name"):
            if name.text and name.text.strip():
                yield channel_key(name.text), key


def load_catalog(now):
    catalog = defaultdict(set)
    for url in SOURCES:
        with tempfile.TemporaryFile() as archive:
            download_gzip(url, archive)
            archive.seek(0)
            for name, key in read_channels(archive, now):
                catalog[name].add(key)
    if not catalog:
        raise ValueError("Nenhum canal identificado com programação atual")
    return dict(catalog)
