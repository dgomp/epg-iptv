"""Validação incremental de estrutura e atualidade da programação XMLTV."""

from datetime import UTC, datetime, timedelta
from xml.parsers import expat


def parse_time(value):
    # XMLTV assume UTC na ausência de fuso. O provedor usa segundos e offset numérico.
    value = value.strip()
    if len(value) < 14 or not value[:14].isdigit():
        raise ValueError("Horário XMLTV incompleto")
    if len(value) == 14:
        value += " +0000"
    return datetime.strptime(value, "%Y%m%d%H%M%S %z")


def covers_window(attrs, now, horizon):
    try:
        start = parse_time(attrs.get("start", ""))
        if start >= horizon:
            return False
        if "stop" not in attrs:
            return start >= now
        stop = parse_time(attrs["stop"])
        return stop > start and stop > now
    except ValueError:
        # Um horário inválido não deve invalidar a programação dos demais canais.
        return False


def validate_and_extract(source, target, limit, *, now=None):
    now = now or datetime.now(UTC)
    horizon = now + timedelta(hours=24)
    parser = expat.ParserCreate()
    depth = 0
    has_channel = False
    has_programme = False
    current = False

    def start(name, attrs):
        nonlocal depth, has_channel, has_programme, current
        if depth == 0 and name != "tv":
            raise ValueError("Raiz XMLTV inválida")
        if depth == 1:
            if name == "channel" and attrs.get("id", "").strip():
                has_channel = True
            if name == "programme" and attrs.get("channel", "").strip():
                has_programme = True
                if not current:
                    current = covers_window(attrs, now, horizon)
        depth += 1

    def end(name):
        nonlocal depth
        depth -= 1

    def reject_doctype(*args):
        raise ValueError("DTD não permitida no EPG")

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    while chunk := source.read(128 * 1024):
        if target.tell() + len(chunk) > limit:
            raise ValueError("XML excede o limite configurado")
        parser.Parse(chunk, False)
        target.write(chunk)
    parser.Parse(b"", True)
    if not (has_channel and has_programme):
        raise ValueError("XMLTV sem canais ou programação")
    if not current:
        raise ValueError("XMLTV sem programa em andamento ou previsto nas próximas 24 horas")
