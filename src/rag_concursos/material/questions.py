"""Extração das questões inéditas do material e do gabarito comentado."""

import re

from rag_concursos.material.models import DocMeta, Question, Section

_QUESTAO = re.compile(r"^Questão (\d+) \(estilo ([^)]+)\)$")
_GABARITO = re.compile(r"^Questão (\d+): gabarito ([A-E])\b")
_ALTERNATIVA = re.compile(r"^\(([A-E])\) (.*)$")
_CONJUNTOS_VALIDOS = (["A", "B", "C", "D"], ["A", "B", "C", "D", "E"])  # IFSP/UNICENTRO usam 4


def _split_blocks(linhas: list[str], pattern: re.Pattern) -> list[tuple[re.Match, list[str]]]:
    blocks: list[tuple[re.Match, list[str]]] = []
    for linha in linhas:
        m = pattern.match(linha)
        if m:
            blocks.append((m, []))
        elif blocks:
            blocks[-1][1].append(linha)
    return blocks


def _parse_corpo(corpo: list[str]) -> tuple[str, dict[str, str]]:
    enunciado: list[str] = []
    alternativas: dict[str, str] = {}
    atual: str | None = None
    for linha in corpo:
        m = _ALTERNATIVA.match(linha)
        if m and m.group(1) not in alternativas:
            atual = m.group(1)
            alternativas[atual] = m.group(2).strip()
        elif atual is not None:
            alternativas[atual] = f"{alternativas[atual]} {linha}".strip()
        else:
            enunciado.append(linha)
    return "\n".join(enunciado).strip(), alternativas


def parse_material_questions(meta: DocMeta, section: Section) -> list[Question]:
    linhas = [l.texto for l in section.linhas]
    corte = linhas.index("Gabarito comentado") if "Gabarito comentado" in linhas else len(linhas)
    questoes = _split_blocks(linhas[:corte], _QUESTAO)
    gabaritos = {
        int(m.group(1)): (m.group(2), "\n".join(corpo).strip())
        for m, corpo in _split_blocks(linhas[corte + 1:], _GABARITO)
    }

    result: list[Question] = []
    for m, corpo in questoes:
        n = int(m.group(1))
        enunciado, alternativas = _parse_corpo(corpo)
        gabarito, comentario = gabaritos.get(n, (None, None))
        completa = (sorted(alternativas) in _CONJUNTOS_VALIDOS and gabarito in alternativas
                    and bool(enunciado))
        result.append(Question(
            id=f"mat-{meta.doc_id:02d}-{n:02d}",
            origem="material",
            doc_id=meta.doc_id,
            banca=m.group(2).strip(),
            orgao=None,
            ano=None,
            enunciado=enunciado,
            alternativas=alternativas,
            gabarito=gabarito,
            comentario=comentario,
            status="ok" if completa else "incompleta",
            trechos_fonte=[],
        ))
    return result
