"""Busca híbrida: vetores + BM25, fundidos por Reciprocal Rank Fusion."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from rag_concursos.index.bm25 import BM25Index
from rag_concursos.index.embedder import Embedder
from rag_concursos.index.vector_store import VectorIndex
from rag_concursos.material.models import Chunk
from rag_concursos.storage.db import load_chunks
from rag_concursos.texto import normalizar

CANDIDATOS = 20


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
    def __init__(self, chunks: dict[str, Chunk], vectors: VectorIndex, bm25: BM25Index, embedder: Embedder):
        self.chunks = chunks
        self.vectors = vectors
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
        vec = self.vectors.search(self.embedder.embed_query(pergunta), CANDIDATOS, allowed)
        kw = self.bm25.search(pergunta, CANDIDATOS, allowed)
        fused = rrf_fuse([[i for i, _ in vec], [i for i, _ in kw]])
        return [Hit(self.chunks[i], s) for i, s in fused[:k] if i in self.chunks]


def build_retriever(conn: sqlite3.Connection, index_dir: Path, embedder: Embedder) -> HybridRetriever:
    loaded = VectorIndex.load(index_dir)
    if loaded is None:
        raise RuntimeError("Índice não encontrado. Rode `rag ingest` primeiro.")
    vectors, _ = loaded
    chunks = load_chunks(conn)
    return HybridRetriever(chunks, vectors, BM25Index([(i, c.texto) for i, c in chunks.items()]), embedder)
