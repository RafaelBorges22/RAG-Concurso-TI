"""Pipeline de ingestão incremental: só reprocessa PDFs novos, alterados ou removidos."""

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from rag_concursos.index.embedder import Embedder
from rag_concursos.index.vector_store import VectorIndex
from rag_concursos.material.chunker import chunk_document
from rag_concursos.material.parser import parse_document
from rag_concursos.material.questions import parse_material_questions
from rag_concursos.pdf_text import file_hash
from rag_concursos.storage import db


@dataclass
class IngestReport:
    processados: list[int] = field(default_factory=list)
    ignorados: list[int] = field(default_factory=list)
    removidos: list[int] = field(default_factory=list)


def ingest_documents(docs_dir: Path, conn: sqlite3.Connection, embedder: Embedder, index_dir: Path) -> IngestReport:
    report = IngestReport()
    loaded = VectorIndex.load(index_dir)
    if loaded is None or loaded[1] != embedder.nome:
        # sem índice ou modelo trocado: todos os vetores precisam ser refeitos
        index = VectorIndex([], np.zeros((0, 0), np.float32))
        known: dict[int, str] = {}
    else:
        index, _ = loaded
        known = db.get_doc_hashes(conn)

    vistos: set[int] = set()
    for pdf in sorted(Path(docs_dir).glob("DOC *.pdf")):
        h = file_hash(pdf)
        meta, sections = parse_document(pdf)
        vistos.add(meta.doc_id)
        if known.get(meta.doc_id) == h:
            report.ignorados.append(meta.doc_id)
            continue
        chunks = chunk_document(meta, sections)
        questoes = [q for s in sections if s.nome == "Questões inéditas" for q in parse_material_questions(meta, s)]
        antigos = db.replace_document(conn, meta, h, chunks, questoes)
        index = index.without(set(antigos) | {c.id for c in chunks})
        if chunks:
            index = index.add([c.id for c in chunks], embedder.embed_passages([c.texto for c in chunks]))
        report.processados.append(meta.doc_id)

    for doc_id in sorted(set(db.get_doc_hashes(conn)) - vistos):
        index = index.without(set(db.delete_document(conn, doc_id)))
        report.removidos.append(doc_id)

    index.save(index_dir, embedder.nome)
    return report
