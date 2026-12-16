"""Leitura do cabeçalho e segmentação do material nas 7 seções nomeadas."""

import re
from pathlib import Path

from rag_concursos.material.models import SECOES, DocMeta, Line, Section
from rag_concursos.pdf_text import clean_page, extract_pages

_TITULO = re.compile(r"^DOC (\d{2})\. (.+)$")
_PRIORIDADE = re.compile(r"Prioridade:\s*([ABM])\b")
_LEVANTAMENTO = re.compile(r"Questões no levantamento:\s*(\d+)")


def parse_header(first_page: str, arquivo: str) -> DocMeta:
    lines = [l.strip() for l in first_page.splitlines() if l.strip()]
    m = _TITULO.match(lines[0]) if lines else None
    if not m:
        raise ValueError(f"{arquivo}: cabeçalho 'DOC NN. Tema' não encontrado")
    prioridade = _PRIORIDADE.search(first_page)
    if not prioridade:
        raise ValueError(f"{arquivo}: prioridade não encontrada")
    levantamento = _LEVANTAMENTO.search(first_page)
    return DocMeta(
        doc_id=int(m.group(1)),
        tema=m.group(2).strip(),
        prioridade=prioridade.group(1),
        questoes_levantamento=int(levantamento.group(1)) if levantamento else None,
        arquivo=arquivo,
    )


def split_sections(pages: list[str], doc_title: str) -> list[Section]:
    """Divide as páginas (cruas) nas seções. Títulos só valem na ordem esperada."""
    sections: list[Section] = []
    current = Section(0, "Introdução")
    proxima = 0  # índice em SECOES da próxima seção esperada
    for pagina, raw in enumerate(pages, start=1):
        for texto in clean_page(raw, doc_title).splitlines():
            if proxima < len(SECOES) and re.fullmatch(rf"{proxima + 1}\. {re.escape(SECOES[proxima])}\s*", texto):
                if current.numero > 0 or current.linhas:
                    sections.append(current)
                current = Section(proxima + 1, SECOES[proxima])
                proxima += 1
                continue
            if texto:
                current.linhas.append(Line(pagina, texto))
    if current.numero > 0 or current.linhas:
        sections.append(current)
    return sections


def parse_document(path: Path) -> tuple[DocMeta, list[Section]]:
    path = Path(path)
    pages = extract_pages(path)
    meta = parse_header(pages[0], path.name)
    doc_title = f"DOC {meta.doc_id:02d}. {meta.tema}"
    return meta, split_sections(pages, doc_title)
