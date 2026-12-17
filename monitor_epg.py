"""Verifica o tamanho local antes da publicação ou os metadados da última release."""

import argparse
import json
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from config import (
    MAX_RELEASE_AGE_HOURS,
    RELEASE_CRITICAL_PERCENT,
    RELEASE_LIMIT_BYTES,
    RELEASE_WARNING_PERCENT,
)

XML = "epg_latest.xml"
GZIP = XML + ".gz"
CHECK = Path("epg_check.json")


def size_report(size):
    if type(size) is not int or not 0 < size < RELEASE_LIMIT_BYTES:
        raise ValueError("XML vazio ou acima do limite de publicação")
    percent = size * 100 / RELEASE_LIMIT_BYTES
    text = f"XML com {size} bytes ({percent:.2f}% do limite de 2 GiB)."
    if size * 100 >= RELEASE_CRITICAL_PERCENT * RELEASE_LIMIT_BYTES:
        return f"::warning title=EPG crítico::{text} Providencie hospedagem alternativa."
    if size * 100 >= RELEASE_WARNING_PERCENT * RELEASE_LIMIT_BYTES:
        return f"::warning title=EPG próximo do limite::{text} Planeje a hospedagem do XML."
    return text


def assets(release):
    xml = [a for a in release["assets"] if a["name"] == XML]
    gzip = [a for a in release["assets"] if a["name"].endswith(".xml.gz")]
    if len(xml) != 1 or len(gzip) != 1 or any(
        a["state"] != "uploaded" or type(a["size"]) is not int
        or not 0 < a["size"] < RELEASE_LIMIT_BYTES for a in xml + gzip
    ):
        raise ValueError("Anexos da release incompletos ou ambíguos")
    return xml[0], gzip[0]


def identity(release):
    result = {"tag": release["tag_name"]}
    for key, asset in zip(("xml", "gzip"), assets(release)):
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or ""):
            raise ValueError("SHA-256 ausente ou inválido na release")
        result[key] = {k: asset[k] for k in ("name", "size", "digest")}
    return result


def read_check():
    if CHECK.exists():
        data = json.loads(CHECK.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Registro de verificação inválido")
        return data
    return None


def check_release(release, now, check=None):
    published = datetime.fromisoformat(release["published_at"])
    if published > now:
        raise ValueError("Data de publicação futura")
    xml, _ = assets(release)
    verified = published
    if check is not None:
        if check["release"] != identity(release):
            raise ValueError("Release ou anexos divergentes da última verificação")
        verified = datetime.fromisoformat(check["checked_at"])
        if not published <= verified <= now:
            raise ValueError("Data de verificação inconsistente")
    age = now - verified
    if age >= timedelta(hours=MAX_RELEASE_AGE_HOURS):
        event = "verificação" if check is not None else "publicação"
        raise ValueError(f"EPG sem {event} há {age.total_seconds() / 3600:.1f} horas")
    return size_report(xml["size"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, help="Verificar apenas o tamanho deste XML")
    args = parser.parse_args()
    try:
        if args.xml:
            print(size_report(args.xml.stat().st_size))
        else:
            print(check_release(json.load(sys.stdin), datetime.now(UTC), read_check()))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f"::error title=Falha na verificação do EPG::{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
