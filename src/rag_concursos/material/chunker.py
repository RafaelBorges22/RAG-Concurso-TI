"""Divide as seções do material em trechos para indexação."""

import re

from rag_concursos.material.models import Chunk, DocMeta, Line, Section

_ITEM = re.compile(r"^\d+\. ")
_SEM_TRECHOS = {"Questões inéditas"}  # vai para o banco de questões
_COM_SOBREPOSICAO = {"Mapa do tema", "Teoria essencial"}

Unit = list[Line]


def _units(section: Section) -> list[Unit]:
    if section.nome != "Pegadinhas de banca":
        return [[line] for line in section.linhas]
    units: list[Unit] = []
    for line in section.linhas:
        if _ITEM.match(line.texto) or not units:
            units.append([line])
        else:
            units[-1].append(line)
    return units


def _size(units: list[Unit]) -> int:
    textos = [l.texto for u in units for l in u]
    return sum(len(t) for t in textos) + max(len(textos) - 1, 0)


def _make_chunk(meta: DocMeta, section: Section, n: int, units: list[Unit]) -> Chunk:
    lines = [l for u in units for l in u]
    return Chunk(
        id=f"{meta.doc_id:02d}-s{section.numero}-{n:03d}",
        doc_id=meta.doc_id,
        tema=meta.tema,
        prioridade=meta.prioridade,
        secao=section.nome,
        pagina_inicial=lines[0].pagina,
        pagina_final=lines[-1].pagina,
        texto="\n".join(l.texto for l in lines),
    )


def chunk_document(meta: DocMeta, sections: list[Section], max_chars: int = 1800) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in sections:
        if section.nome in _SEM_TRECHOS:
            continue
        overlap = section.nome in _COM_SOBREPOSICAO
        current: list[Unit] = []
        n = 0
        for unit in _units(section):
            if current and _size(current + [unit]) > max_chars:
                n += 1
                chunks.append(_make_chunk(meta, section, n, current))
                carry = [current[-1]] if overlap else []
                current = carry if carry and _size(carry + [unit]) <= max_chars else []
            current.append(unit)
        if current:
            n += 1
            chunks.append(_make_chunk(meta, section, n, current))
    return chunks
