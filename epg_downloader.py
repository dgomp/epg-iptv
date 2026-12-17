"""Atualiza o EPG local a partir do XMLTV compactado."""

import gzip
import logging
import os
import shutil
import sys
import tempfile
import time
import zlib
from contextlib import ExitStack
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.parsers.expat import ExpatError

import requests

from config import CLEANUP_CONFIG, DIRECTORIES, EPG_CONFIG, LOGGING_CONFIG
from xmltv import validate_and_extract

LOGGER = logging.getLogger(__name__)
PREFIX = "epg_ripper_ALL_SOURCES1_"
CHUNK_SIZE = 128 * 1024
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}


def retry_delay(header, minimum):
    if not header:
        return minimum
    try:
        if header.isdecimal():
            seconds = int(header)
        else:
            seconds = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return minimum
    if seconds > EPG_CONFIG["max_retry_after"]:
        raise ValueError("Retry-After excede a espera máxima configurada")
    return max(minimum, seconds)


def download_once(url, target):
    with requests.get(
        url, stream=True, timeout=EPG_CONFIG["timeout"], allow_redirects=False
    ) as response:
        if response.status_code in TRANSIENT_STATUS:
            response.raise_for_status()
        if response.status_code != 200:
            raise ValueError(f"Resposta HTTP inesperada ({response.status_code})")
        for chunk in response.iter_content(CHUNK_SIZE):
            if target.tell() + len(chunk) > EPG_CONFIG["max_gzip_bytes"]:
                raise ValueError("Gzip excede o limite configurado")
            target.write(chunk)


def download_gzip(url, target):
    delays = iter(EPG_CONFIG["retry_delays"])
    while True:
        try:
            download_once(url, target)
            return
        except requests.exceptions.SSLError:
            raise
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
            requests.HTTPError,
        ) as exc:
            delay = next(delays, None)
            if delay is None:
                raise
            reason = type(exc).__name__
            if exc.response is not None:
                reason = f"HTTP {exc.response.status_code}"
                delay = retry_delay(exc.response.headers.get("Retry-After"), delay)
            LOGGER.warning("%s. Nova tentativa em %s s", reason, delay)
        target.seek(0)
        target.truncate()
        time.sleep(delay)


def replace_latest(xml_path):
    """Preserva a versão anterior até que o novo link esteja pronto."""
    with tempfile.TemporaryDirectory(dir=xml_path.parent) as tmp:
        link = Path(tmp) / "epg_latest.xml"
        if os.name == "nt":
            # Um hard link no mesmo volume dispensa a permissão de criar symlinks.
            link.hardlink_to(xml_path)
        else:
            link.symlink_to(xml_path.name)
        os.replace(link, xml_path.parent / link.name)


def new_file(path, rollback):
    # A abertura exclusiva protege arquivos existentes em caso de colisão.
    output = path.open("xb")
    rollback.callback(path.unlink, missing_ok=True)
    return output


class EPGDownloader:
    def __init__(self):
        self.epg_url = EPG_CONFIG["url"]
        self.output_dir = DIRECTORIES["epg_files"]
        self.backup_dir = DIRECTORIES["backups"]

    def create_directories(self):
        for directory in (self.output_dir, self.backup_dir):
            Path(directory).mkdir(parents=True, exist_ok=True)

    def download_epg(self):
        try:
            self.create_directories()
            stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
            xml = Path(self.output_dir) / f"{PREFIX}{stamp}.xml"
            archive = xml.with_suffix(".xml.gz")
            backup = Path(self.backup_dir) / xml.name
            with ExitStack() as rollback:
                with new_file(archive, rollback) as target:
                    download_gzip(self.epg_url, target)
                with gzip.open(archive, "rb") as source, new_file(xml, rollback) as target:
                    validate_and_extract(source, target, EPG_CONFIG["max_xml_bytes"])
                with xml.open("rb") as source, new_file(backup, rollback) as target:
                    shutil.copyfileobj(source, target, CHUNK_SIZE)
                replace_latest(xml)
                rollback.pop_all()
            LOGGER.info("Download concluído com sucesso! %s", xml.name)
            return True
        except requests.RequestException as exc:
            LOGGER.error("Falha de rede (%s)", type(exc).__name__)
        except (OSError, EOFError, ExpatError, zlib.error, ValueError) as exc:
            LOGGER.error("Falha na atualização (%s) %s", type(exc).__name__, exc)
        return False

    def cleanup_old_files(self, keep_days=None):
        if keep_days is None:
            keep_days = CLEANUP_CONFIG["keep_days"]
        if keep_days < 0:
            raise ValueError("A retenção não pode ser negativa")
        cutoff = time.time() - keep_days * 86400
        directory = Path(self.output_dir)
        latest = directory / "epg_latest.xml"
        for path in directory.glob(f"{PREFIX}*.xml"):
            if path.is_symlink() or not path.is_file():
                continue
            if path.stat().st_mtime < cutoff and not path.samefile(latest):
                path.unlink()


def main():
    logging.basicConfig(
        level=LOGGING_CONFIG["level"],
        format=LOGGING_CONFIG["format"],
        handlers=[logging.FileHandler(LOGGING_CONFIG["file"]), logging.StreamHandler(sys.stdout)],
    )
    downloader = EPGDownloader()
    if not downloader.download_epg():
        return 1
    try:
        downloader.cleanup_old_files()
    except OSError as exc:
        LOGGER.warning("Não foi possível limpar XMLs antigos (%s)", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
