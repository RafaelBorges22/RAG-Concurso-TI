"""Pipeline de ingestão incremental: só reprocessa PDFs novos, alterados ou removidos."""

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from pypdf.errors import PyPdfError

from rag_concursos.index.embedder import Embedder
from rag_concursos.index.vector_store import VectorIndex
from rag_concursos.material.chunker import chunk_document
from rag_concursos.material.parser import parse_document
from rag_concursos.material.questions import parse_material_questions
from rag_concursos.pdf_text import file_hash
from rag_concursos.storage import db

_DOC_NO_NOME = re.compile(r"^DOC (\d{2})\b")


@dataclass
class IngestReport:
    processados: list[int] = field(default_factory=list)
    ignorados: list[int] = field(default_factory=list)
    removidos: list[int] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def _indice_inicial(conn: sqlite3.Connection, embedder: Embedder, index_dir: Path) -> tuple[VectorIndex, dict[int, str]]:
    """Índice existente e hashes conhecidos; vazio (= reprocessar tudo) se faltar, mudar o modelo
    ou se o índice não bater com os trechos do banco (ex.: ingestão anterior interrompida)."""
    vazio = VectorIndex([], np.zeros((0, 0), np.float32)), {}
    loaded = VectorIndex.load(index_dir)
    if loaded is None or loaded[1] != embedder.nome:
        return vazio
    index, _ = loaded
    if set(index.ids) != set(db.load_chunks(conn)):
        return vazio
    return index, db.get_doc_hashes(conn)


def ingest_documents(docs_dir: Path, conn: sqlite3.Connection, embedder: Embedder, index_dir: Path) -> IngestReport:
    report = IngestReport()
    index, known = _indice_inicial(conn, embedder, index_dir)

    vistos: set[int] = set()
    for pdf in sorted(Path(docs_dir).glob("DOC *.pdf")):
        m = _DOC_NO_NOME.match(pdf.name)
        if m:  # mesmo com erro de leitura, o DOC não é tratado como removido
            vistos.add(int(m.group(1)))
        try:
            h = file_hash(pdf)
            meta, sections = parse_document(pdf)
        except (ValueError, PyPdfError, OSError) as e:
            report.erros.append(f"{pdf.name}: {e}")
            continue
        vistos.add(meta.doc_id)
        if known.get(meta.doc_id) == h:
            report.ignorados.append(meta.doc_id)
            continue
        chunks = chunk_document(meta, sections)
        questoes = [q for s in sections if s.nome == "Questões inéditas" for q in parse_material_questions(meta, s)]
        novos = embedder.embed_passages([c.texto for c in chunks]) if chunks else None
        antigos = db.replace_document(conn, meta, h, chunks, questoes)
        index = index.without(set(antigos) | {c.id for c in chunks})
        if chunks:
            index = index.add([c.id for c in chunks], novos)
        index.save(index_dir, embedder.nome)  # mantém disco e banco em sincronia a cada DOC
        report.processados.append(meta.doc_id)

    for doc_id in sorted(set(db.get_doc_hashes(conn)) - vistos):
        index = index.without(set(db.delete_document(conn, doc_id)))
        report.removidos.append(doc_id)

    index.save(index_dir, embedder.nome)
    if report.processados or report.removidos:
        db.cache_clear(conn)  # respostas antigas podem citar páginas que mudaram
    return report
