"""Validação incremental de estrutura e atualidade da programação XMLTV."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from xml.parsers import expat

BLOCK_SIZE = 128 * 1024


def reject_doctype(*args):
    raise ValueError("DTD não permitida no EPG")


@dataclass(frozen=True)
class Guide:
    input_bytes: int
    channels: int
    repeated_ids: int
    programmes: int
    formatting: frozenset[str]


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
    """Use target=None para inspecionar antes da segunda passagem pelo gzip."""
    now = now or datetime.now(UTC)
    horizon = now + timedelta(hours=24)
    parser = expat.ParserCreate()
    stack = []
    channels = set()
    references = set()
    repeated_ids = programmes = total = 0
    formatting = {"tv", "channel", "programme"}
    current = False

    def start(name, attrs):
        nonlocal repeated_ids, programmes, current
        depth = len(stack)
        if depth == 0 and name != "tv":
            raise ValueError("Raiz XMLTV inválida")
        if depth == 1:
            if name == "channel":
                key = attrs.get("id", "")
                if not key.strip():
                    raise ValueError("Canal sem identificador")
                repeated_ids += key in channels
                channels.add(key)
            if name == "programme":
                key = attrs.get("channel", "")
                if not key.strip():
                    raise ValueError("Programa sem canal")
                references.add(key)
                programmes += 1
                if not current:
                    current = covers_window(attrs, now, horizon)
        stack.append(name)

    def end(name):
        stack.pop()

    def text(value):
        # Na dúvida, preserve a formatação de todos os elementos desse tipo.
        if stack and len(stack) <= 2 and value.strip(" \t\r\n"):
            formatting.discard(stack[-1])

    def cdata():
        if stack:
            formatting.discard(stack[-1])

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    parser.StartCdataSectionHandler = cdata
    while chunk := source.read(BLOCK_SIZE):
        if total < 4 and (chunk.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\0" in chunk[:4]):
            formatting.clear()
        total += len(chunk)
        if total > limit:
            raise ValueError("XML excede o limite configurado")
        parser.Parse(chunk, False)
        if target is not None:
            target.write(chunk)
    parser.Parse(b"", True)
    if not (channels and programmes):
        raise ValueError("XMLTV sem canais ou programação")
    if not references <= channels:
        raise ValueError("Programa referencia canal não declarado")
    if not current:
        raise ValueError("XMLTV sem programa em andamento ou previsto nas próximas 24 horas")
    return Guide(total, len(channels), repeated_ids, programmes, frozenset(formatting))


def compact_xml(source, target, guide, limit):
    """Relê a mesma entrada validada. Copia os bytes originais entre recuos."""
    parser = expat.ParserCreate()
    stack = []
    offset = written = 0

    def start(name, attrs):
        preserve = attrs.get("xml:space", "default") != "default"
        if stack:
            preserve |= stack[-1][1]
        stack.append((name, preserve))

    def end(name):
        stack.pop()

    def raw(token):
        nonlocal cursor
        if not stack or len(stack) > 2:
            return
        name, preserve = stack[-1]
        if preserve or name not in guide.formatting or token.strip(" \t\r\n"):
            return
        # Expat entrega tokens literais, inclusive comentários e referências.
        # Não tocar em tokens partidos nem em outras codificações por engano.
        index = parser.CurrentByteIndex - offset
        end_index = index + len(token)
        if index >= cursor and chunk[index:end_index] == token.encode("ascii"):
            output.extend(chunk[cursor:index])
            cursor = end_index

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.DefaultHandler = raw
    parser.StartDoctypeDeclHandler = reject_doctype
    while chunk := source.read(BLOCK_SIZE):
        if offset + len(chunk) > guide.input_bytes:
            raise ValueError("Entrada mudou durante a otimização")
        cursor = 0
        output = bytearray()
        parser.Parse(chunk, False)
        output.extend(chunk[cursor:])
        written += len(output)
        if written > limit:
            raise ValueError("XML de saída excede o limite de publicação")
        target.write(output)
        offset += len(chunk)
    parser.Parse(b"", True)
    if offset != guide.input_bytes:
        raise ValueError("Entrada mudou durante a otimização")
