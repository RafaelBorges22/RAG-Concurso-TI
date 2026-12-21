"""Busca híbrida: vetores + BM25, fundidos por Reciprocal Rank Fusion."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass

import numpy as np

from rag_concursos.storage.db import Conexao
from rag_concursos.index.bm25 import BM25Index
from rag_concursos.index.embedder import Embedder
from rag_concursos.material.models import Chunk
from rag_concursos.storage import db
from rag_concursos.texto import normalizar

CANDIDATOS = 20

BuscaVetorial = Callable[[np.ndarray, int, set[str] | None], list[tuple[str, float]]]


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def rrf_fuse(rankings: list[list[str]], k_rrf: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k_rrf + pos)
    return sorted(scores.items(), key=lambda x: -x[1])


class HybridRetriever:
    def __init__(self, chunks: dict[str, Chunk], buscar_vetores: BuscaVetorial, bm25: BM25Index,
                 embedder: Embedder):
        self.chunks = chunks
        self.buscar_vetores = buscar_vetores
        self.bm25 = bm25
        self.embedder = embedder

    def search(self, pergunta: str, k: int = 5, doc_ids: list[int] | None = None,
               secoes: list[str] | None = None) -> list[Hit]:
        allowed: set[str] | None = None
        if doc_ids or secoes:
            alvo = {normalizar(s) for s in secoes or []}
            allowed = {
                cid for cid, c in self.chunks.items()
                if (not doc_ids or c.doc_id in doc_ids) and (not alvo or normalizar(c.secao) in alvo)
            }
            if not allowed:
                return []
        vec = self.buscar_vetores(self.embedder.embed_query(pergunta), CANDIDATOS, allowed)
        kw = self.bm25.search(pergunta, CANDIDATOS, allowed)
        fused = rrf_fuse([[i for i, _ in vec], [i for i, _ in kw]])
        return [Hit(self.chunks[i], s) for i, s in fused[:k] if i in self.chunks]


def build_retriever(abrir: Callable[[], AbstractContextManager[Conexao]], embedder: Embedder) -> HybridRetriever:
    """Trechos e BM25 ficam em memória; a busca vetorial vai ao banco (pgvector) a cada pergunta.

    `abrir()` devolve uma conexão para usar com `with` (na API, emprestada do pool).
    """
    with abrir() as conn:
        if db.modelo_do_indice(conn) is None:
            raise RuntimeError("Índice não encontrado. Rode `rag ingest` primeiro.")
        chunks = db.load_chunks(conn)
    if not chunks:
        raise RuntimeError("Índice não encontrado. Rode `rag ingest` primeiro.")

    def buscar(consulta: np.ndarray, k: int, permitidos: set[str] | None) -> list[tuple[str, float]]:
        with abrir() as conn:
            return db.buscar_vetores(conn, consulta, k, permitidos)

    return HybridRetriever(chunks, buscar, BM25Index([(i, c.texto) for i, c in chunks.items()]), embedder)
