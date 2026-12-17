"""Confere uma M3U local ou grava uma cópia com associações XMLTV brasileiras."""

import argparse
import os
import re
import sys
import zlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from xml.parsers.expat import ExpatError

import requests

from canais_br import SOURCES, channel_key, load_catalog

DURATION = re.compile(r"#EXTINF:\s*[+-]?\d+(?:\.\d+)?", re.IGNORECASE)
ATTRIBUTE = re.compile(r'\s+([\w.-]+)\s*=\s*"([^"]*)"')


def match_entry(line, catalog, replace_unknown, known_ids):
    """Só altera atributos de entradas sem ambiguidade. Nunca interpreta a URL."""
    duration = DURATION.match(line)
    if not duration:
        return line, "formato não reconhecido"
    pos = duration.end()
    attrs = {}
    while attr := ATTRIBUTE.match(line, pos):
        name = attr[1].casefold()
        if name in attrs:
            return line, "atributo duplicado"
        attrs[name] = attr
        pos = attr.end()
    tail = line[pos:].lstrip()
    if not tail.startswith(","):
        return line, "formato não reconhecido"

    key = channel_key(tail[1:])
    alias = attrs.get("tvg-name")
    if alias and alias[2].strip() and channel_key(alias[2]) != key:
        return line, "nomes divergentes"
    candidates = catalog.get(key)
    if not candidates:
        return line, "sem correspondência"
    if len(candidates) != 1:
        return line, "ambíguos"
    channel_id, = candidates
    current = attrs.get("tvg-id")
    if current:
        if current[2] == channel_id:
            return line, "já associados"
        if current[2].strip() and (not replace_unknown or current[2] in known_ids):
            return line, "IDs preservados"
        start, end = current.span(2)
        return line[:start] + channel_id + line[end:], "associações"
    end = duration.end()
    return f'{line[:end]} tvg-id="{channel_id}"{line[end:]}', "associações"


def transform(source, target, catalog, *, replace_unknown=False, add_sources=False):
    header = source.readline()
    if not re.match(r"^\ufeff?#EXTM3U(?:\s|$)", header):
        raise ValueError("A lista deve começar com #EXTM3U")
    if add_sources:
        if re.search(r"\b(?:url-tvg|x-tvg-url|tvg-url)\s*=", header, re.IGNORECASE):
            raise ValueError("A lista já define fontes. Execute sem --incluir-fontes")
        start = header.index("#EXTM3U") + len("#EXTM3U")
        header = f'{header[:start]} x-tvg-url="{",".join(SOURCES)}"{header[start:]}'
    if target:
        target.write(header)

    known_ids = set().union(*catalog.values())
    totals = Counter()
    pending = False
    for line in source:
        if line.startswith("#EXT-X-"):
            raise ValueError("Lista HLS de segmentos não suportada")
        if line.upper().startswith("#EXTINF:"):
            if pending:
                raise ValueError("Entrada sem endereço na M3U")
            pending = True
            line, status = match_entry(line, catalog, replace_unknown, known_ids)
            totals[status] += 1
        elif line.strip() and not line.lstrip().startswith("#"):
            pending = False
        if target:
            target.write(line)
    if pending or not totals:
        raise ValueError("Lista incompleta ou sem canais")
    return totals


def process(path, catalog, generate, **options):
    # Validar a lista inteira antes de criar o destino, mantendo BOM e quebras.
    with path.open(encoding="utf-8", newline="") as source:
        totals = transform(source, None, catalog, **options)
        if not generate:
            return totals, None
        folder = Path("privado")
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.is_junction():
            raise ValueError("Use uma pasta privado local, sem redirecionamento")
        dest = folder / datetime.now(UTC).strftime("tv-%Y%m%d-%H%M%S-%f.m3u")
        source.seek(0)
        with open(dest, "x", encoding="utf-8", newline="", opener=private_file) as target:
            transform(source, target, catalog, **options)
    return totals, dest


def private_file(path, flags):
    return os.open(path, flags, 0o600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lista", type=Path, help="Arquivo M3U local em UTF-8")
    parser.add_argument("--gerar", action="store_true", help="Gravar nova cópia em privado/")
    parser.add_argument("--incluir-fontes", action="store_true", help="Incluir URLs BR2 e BR1 no cabeçalho")
    parser.add_argument("--substituir-desconhecidos", action="store_true",
                        help="Permitir trocar IDs ausentes dos dois catálogos ativos")
    args = parser.parse_args()
    try:
        if not args.lista.is_file():
            raise ValueError("Selecione um arquivo local existente")
        catalog = load_catalog(datetime.now(UTC))
        totals, dest = process(
            args.lista, catalog, args.gerar,
            add_sources=args.incluir_fontes,
            replace_unknown=args.substituir_desconhecidos,
        )
    except (requests.RequestException, OSError, EOFError, zlib.error, ExpatError, UnicodeError) as exc:
        print(f"Falha ao ler as grades ou processar a lista ({type(exc).__name__}).", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Cópia privada" if dest else "Simulação", f"({totals.total()} entradas)")
    for label, count in totals.items():
        print(label, count)
    if dest:
        print("Arquivo gerado em", dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
