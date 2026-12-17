"""Verifica o tamanho local antes da publicação ou os metadados da última release."""

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from config import MAX_RELEASE_AGE_HOURS, RELEASE_LIMIT_BYTES, RELEASE_WARNING_PERCENT


def size_report(size):
    if not 0 < size < RELEASE_LIMIT_BYTES:
        raise ValueError("XML vazio ou acima do limite de publicação")
    percent = size * 100 / RELEASE_LIMIT_BYTES
    text = f"XML com {size} bytes ({percent:.2f}% do limite de 2 GiB)."
    if size * 100 >= RELEASE_WARNING_PERCENT * RELEASE_LIMIT_BYTES:
        return f"::warning title=EPG próximo do limite::{text} Planeje a hospedagem do XML."
    return text


def check_release(release, now):
    published = datetime.fromisoformat(release["published_at"])
    age = now - published
    if age < timedelta(0):
        raise ValueError("Data de publicação futura")
    if age >= timedelta(hours=MAX_RELEASE_AGE_HOURS):
        raise ValueError(f"EPG sem publicação há {age.total_seconds() / 3600:.1f} horas")
    uploads = {
        asset["name"]: asset["size"]
        for asset in release["assets"]
        if asset["state"] == "uploaded" and asset["size"] > 0
    }
    if "epg_latest.xml" not in uploads or not any(n.endswith(".xml.gz") for n in uploads):
        raise ValueError("Anexos da release incompletos. Confira o XML e o gzip.")
    return size_report(uploads["epg_latest.xml"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, help="Verificar apenas o tamanho deste XML")
    args = parser.parse_args()
    try:
        if args.xml:
            print(size_report(args.xml.stat().st_size))
        else:
            print(check_release(json.load(sys.stdin), datetime.now(UTC)))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f"::error title=Falha na verificação do EPG::{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
