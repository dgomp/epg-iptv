"""Lista candidatos à revisão. Não modifica arquivos, tags nem releases."""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from config import CLEANUP_CONFIG, DIRECTORIES
from epg_downloader import PREFIX
from monitor_epg import GZIP, XML, assets

VERSION = re.compile(re.escape(PREFIX) + r"[0-9]{8}_[0-9]{6}(?:_[0-9]{6})?\.xml")


def local_candidates(directory, backups, days):
    if days < 0:
        raise ValueError("A retenção não pode ser negativa")
    latest = directory / XML
    if not latest.is_file() or not latest.stat().st_size:
        raise ValueError("XML ativo ausente ou vazio")
    cutoff = time.time() - days * 86400
    groups = []
    for xml in directory.iterdir():
        if not VERSION.fullmatch(xml.name):
            continue
        group = (xml, xml.with_suffix(".xml.gz"), backups / xml.name)
        if any(p.is_symlink() or not p.is_file() or not p.stat().st_size for p in group):
            continue
        if any(p.samefile(latest) for p in group):
            continue
        if xml.stat().st_size == group[2].stat().st_size:
            groups.append(group)
    # Além da versão ativa, reservar o conjunto completo mais recente.
    groups.sort(key=lambda group: group[0].name, reverse=True)
    return [
        (xml.name, sum(p.stat().st_size for p in (xml, archive, backup)))
        for xml, archive, backup in groups[1:]
        if all(p.stat().st_mtime < cutoff for p in (xml, archive, backup))
    ]


def release_candidates(releases, latest, keep, protected):
    if keep < 1:
        raise ValueError("Mantenha pelo menos uma release")
    tags = [r["tag_name"] for r in releases]
    if latest not in tags or len(tags) != len(set(tags)) or not set(protected) <= set(tags):
        raise ValueError("Inventário incompleto, ambíguo ou com referência desconhecida")
    versions = []
    for release in releases:
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or not re.fullmatch(r"epg-[0-9]+", tag):
            continue
        if len(release["assets"]) != 2:
            continue
        try:
            xml, archive = assets(release)
        except ValueError:
            continue
        name = archive["name"]
        if name != GZIP and not VERSION.fullmatch(name.removesuffix(".gz")):
            continue
        versions.append((datetime.fromisoformat(release["published_at"]), tag,
                         xml["size"] + archive["size"]))
    versions.sort(reverse=True)
    return [(tag, size) for _, tag, size in versions[keep:] if tag != latest and tag not in protected]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest", help="Tag atual. Lê as páginas de releases do GitHub pela entrada padrão")
    parser.add_argument("--protect", action="append", default=[], help="Tag histórica a preservar")
    parser.add_argument("--keep", type=int, default=CLEANUP_CONFIG["keep_releases"])
    parser.add_argument("--days", type=int, default=CLEANUP_CONFIG["keep_days"])
    args = parser.parse_args()
    if args.latest:
        releases = [r for page in json.load(sys.stdin) for r in page]
        candidates = release_candidates(releases, args.latest, args.keep, args.protect)
    else:
        candidates = local_candidates(
            Path(DIRECTORIES["epg_files"]), Path(DIRECTORIES["backups"]), args.days
        )
    print("SIMULAÇÃO. Confira as referências históricas antes de qualquer decisão.")
    for name, size in candidates:
        print(f"{name}  {size} bytes")
    print(f"{len(candidates)} candidatos, {sum(size for _, size in candidates)} bytes nominais")


if __name__ == "__main__":
    main()
