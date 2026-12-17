"""Validação estrutural de XMLTV sem construir a árvore em memória."""

from xml.parsers import expat


def validate_and_extract(source, target, limit):
    parser = expat.ParserCreate()
    depth = 0
    has_channel = False
    has_programme = False

    def start(name, attrs):
        nonlocal depth, has_channel, has_programme
        if depth == 0 and name != "tv":
            raise ValueError("Raiz XMLTV inválida")
        if depth == 1:
            if name == "channel" and attrs.get("id", "").strip():
                has_channel = True
            if name == "programme" and attrs.get("channel", "").strip():
                has_programme = True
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
