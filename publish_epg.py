"""Prévia local e publicação opcional de um par XML/gzip já validado."""

import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import requests

from epg_downloader import EPGDownloader, digest
from monitor_epg import (
    CHECK,
    GZIP,
    XML,
    check_release,
    identity,
    read_check,
    size_report,
)

NOTICE = (
    "A licença MIT cobre o código e a documentação originais do projeto. "
    "Os dados de programação, descrições, imagens e logotipos de terceiros "
    "não são licenciados por este repositório. Consulte os respectivos titulares."
)


def describe(path, name):
    with path.open("rb") as stream:
        return {"name": name, "size": path.stat().st_size, "digest": digest(stream)}


class Releases:
    def __init__(self):
        repo = os.environ["GITHUB_REPOSITORY"]
        self.api = f"https://api.github.com/repos/{repo}/releases"
        self.upload = f"https://uploads.github.com/repos/{repo}/releases"
        self.session = requests.Session()
        self.session.headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]

    def request(self, method, url, **kwargs):
        response = self.session.request(
            method, url, timeout=(15, 300), allow_redirects=False, **kwargs
        )
        if not 200 <= response.status_code < 300:
            raise ValueError(f"GitHub retornou HTTP {response.status_code} em {method}")
        return response.json()

    def latest(self):
        # Ausência da primeira release é diferente de falha ao consultar latest.
        if self.request("GET", self.api, params={"per_page": 1}) == []:
            return None
        return self.request("GET", self.api + "/latest")

    def publish(self, paths, expected):
        tag = f"epg-{os.environ['GITHUB_RUN_NUMBER']}"
        draft = self.request("POST", self.api, json={
            "tag_name": tag, "name": f"EPG atualizado - {tag}",
            "target_commitish": os.environ["GITHUB_SHA"], "draft": True,
            "body": f"Guia XMLTV em `{XML}` e `{GZIP}`.\n\n{NOTICE}",
        })
        release_id = draft["id"]
        url = f"{self.api}/{release_id}"
        for name, path in paths.items():
            with path.open("rb") as stream:
                self.request(
                    "POST", f"{self.upload}/{release_id}/assets", params={"name": name},
                    headers={"Content-Type": "application/octet-stream"}, data=stream,
                )
        expected = {"tag": tag, **expected}
        if identity(self.request("GET", url)) != expected:
            raise ValueError("Rascunho divergente. Publicação interrompida")
        self.request("PATCH", url, json={"draft": False, "make_latest": "true"})
        release = self.request("GET", self.api + "/latest")
        if identity(release) != expected:
            raise ValueError("A release publicada não corresponde a latest")
        return release


def update_release(api, app, previous):
    files = {"xml": describe(app.xml, XML), "gzip": describe(app.archive, GZIP)}
    release = api.latest()
    if release is None and previous is not None:
        raise ValueError("Histórico de releases ausente")
    if release is not None:
        remote = identity(release)
        if files["xml"] == remote["xml"]:
            # O cabeçalho gzip pode variar mesmo com XML idêntico.
            same_archive = files["gzip"]["digest"] == remote["gzip"]["digest"]
            if not same_archive and (previous is None or previous["release"] != remote):
                raise ValueError("Gzip remoto sem correspondência verificada")
            return release, False
    return api.publish({XML: app.xml, GZIP: app.archive}, files), True


def record_check(release, guide, created, now):
    check = {"checked_at": now.isoformat(), "release": identity(release)}
    check_release(release, now, check)
    size = check["release"]["xml"]["size"]
    action = "nova publicação" if created else "XML idêntico, release mantida"
    status = (
        f"EPG verificado em {now:%Y-%m-%d %H:%M:%S} UTC\n"
        f"Arquivo mais recente: {XML}\nTamanho: {size} bytes\n"
        f"Release: {release['tag_name']} ({action})\n"
        f"Publicação: {release['published_at']}\n"
        f"Entrada: {guide.input_bytes} bytes\nEconomia: {guide.input_bytes - size} bytes\n"
        f"Canais distintos: {guide.channels}\nIDs repetidos: {guide.repeated_ids}\n"
        f"Programas: {guide.programmes}\nSHA-256: {check['release']['xml']['digest'][7:]}\n"
    )
    Path("epg_status.txt").write_text(status, encoding="utf-8")
    CHECK.write_text(json.dumps(check, indent=2) + "\n", encoding="utf-8")
    print(action)


def main():
    logging.basicConfig(level=logging.INFO)
    mode = os.getenv("EPG_PUBLICATION", "")
    if mode not in ("", "original", "compact"):
        raise ValueError("EPG_PUBLICATION inválida")
    app = EPGDownloader()
    if not app.download_epg(compact=mode != "original"):
        return 1
    print(size_report(app.xml.stat().st_size))
    if not mode:
        print("::notice::Prévia da otimização concluída. Publicação desativada.")
        return 0
    release, created = update_release(Releases(), app, read_check())
    record_check(release, app.guide, created, datetime.now(UTC))
    return 0


if __name__ == "__main__":
    sys.exit(main())
