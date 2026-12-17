from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def docs_dir() -> Path:
    return ROOT / "Documents"


class FakeEmbedder:
    """Saco-de-palavras com hashing: determinístico, sem baixar modelo."""

    nome = "fake"
    dim = 64

    def _vec(self, text: str):
        import zlib

        import numpy as np

        from rag_concursos.index.bm25 import tokenize

        v = np.zeros(self.dim, dtype=np.float32)
        for tok in tokenize(text):
            v[zlib.crc32(tok.encode()) % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_passages(self, texts):
        import numpy as np

        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), np.float32)

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


class FakeLLM:
    """Devolve respostas em sequência ou levanta a exceção dada; registra as chamadas."""

    def __init__(self, respostas, nome: str = "fake"):
        self.respostas = respostas
        self.nome = nome
        self.chamadas: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.chamadas.append((system, user))
        if isinstance(self.respostas, Exception):
            raise self.respostas
        return self.respostas[len(self.chamadas) - 1]


@pytest.fixture
def fake_llm_cls():
    return FakeLLM


@pytest.fixture
def retriever_doc01(tmp_path, docs_dir, fake_embedder):
    import shutil

    from rag_concursos.index.hybrid import build_retriever
    from rag_concursos.ingest import ingest_documents
    from rag_concursos.storage import db

    d = tmp_path / "docs01"
    d.mkdir()
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx01")
    return build_retriever(conn, tmp_path / "idx01", fake_embedder)


def questao(id="q1", origem="prova", doc_id=1, banca="FGV", status="ok", gabarito="A",
            alternativas=None, comentario=None):
    """Question sintética; alternativas padrão A–E com texto 'alt X'."""
    from rag_concursos.material.models import Question

    if alternativas is None:
        alternativas = {letra: f"alt {letra}" for letra in "ABCDE"}
    return Question(
        id=id, origem=origem, doc_id=doc_id, banca=banca, orgao="Órgão X", ano="2025",
        enunciado=f"Enunciado sintético {id}", alternativas=alternativas,
        gabarito=gabarito, comentario=comentario, status=status, trechos_fonte=[],
    )
