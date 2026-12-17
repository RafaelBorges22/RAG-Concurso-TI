"""Parser genérico de gabaritos extraídos de PDFs de bancas diferentes."""

import re
from collections import deque

def _tokens(texto: str) -> list[tuple[str, str]]:
    """Tokeniza (por palavras inteiras) em ('num', n) e ('resp', letra ou '' se anulada)."""
    saida: list[tuple[str, str]] = []
    # Pontuação separa tokens; letras Unicode ficam juntas (QUESTÃO é uma palavra só).
    for palavra in re.findall(r"\d+|[^\W\d_]+\*?|\*", texto):
        if re.fullmatch(r"\d{1,3}", palavra):
            saida.append(("num", palavra))
        elif re.fullmatch(r"[A-E]\*?", palavra):
            saida.append(("resp", palavra[0]))
        elif palavra == "X" or palavra == "*" or palavra.lower() == "anulada":
            saida.append(("resp", ""))
    return saida


def _corridas(tokens: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Reescreve corridas de 2+ números como sequência contínua."""
    saida: list[tuple[str, str]] = []
    i = 0
    while i < len(tokens):
        if tokens[i][0] != "num":
            saida.append(tokens[i])
            i += 1
            continue
        j = i
        while j < len(tokens) and tokens[j][0] == "num":
            j += 1
        tamanho = j - i
        if tamanho >= 2:
            primeiro = int(tokens[i][1])
            saida.extend(("num", str(n)) for n in range(primeiro, primeiro + tamanho))
        else:
            saida.append(tokens[i])
        i = j
    return saida


def parse_gabarito(texto: str, bloco: str, total: int) -> dict[int, str | None]:
    """Extrai {questão: letra} do texto de um gabarito; None = anulada."""
    texto = re.sub(r"\s+", " ", texto)
    bloco = re.sub(r"\s+", " ", bloco).strip()
    achado = re.search(re.escape(bloco), texto, re.IGNORECASE)
    if achado is None:
        raise ValueError(f"Bloco do gabarito não encontrado: {bloco!r}")

    respostas: dict[int, str | None] = {}
    pendentes: deque[int] = deque()
    for tipo, valor in _corridas(_tokens(texto[achado.end():])):
        if tipo == "num":
            n = int(valor)
            if 1 <= n <= total and n not in respostas and n not in pendentes:
                pendentes.append(n)
        elif pendentes:
            respostas[pendentes.popleft()] = valor or None
            if len(respostas) == total:
                break

    if len(respostas) < total:
        raise ValueError(
            f"Gabarito do bloco {bloco!r} incompleto: {len(respostas)} de {total} respostas"
        )
    return dict(sorted(respostas.items()))
