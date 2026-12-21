from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _postgres():
    import banco_teste

    banco_teste.iniciar()
    yield
    banco_teste.encerrar()


@pytest.fixture(autouse=True)
def _bancos_descartaveis():
    import banco_teste

    banco_teste.limpar()
    yield
    from rag_concursos.api.app import fechar_pools

    fechar_pools()  # apps de teste sem `with TestClient(...)` não passam pelo encerramento


@pytest.fixture
def conn():
    import banco_teste

    c = banco_teste.novo_banco()
    yield c
    c.close()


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
    import banco_teste

    conn = banco_teste.novo_banco()
    ingest_documents(d, conn, fake_embedder)
    from contextlib import nullcontext

    return build_retriever(lambda: nullcontext(conn), fake_embedder)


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


def _semear(settings) -> None:
    """Banco sintético da API: 3 temas, uma questão de material e seis de prova (várias inelegíveis)."""
    from rag_concursos.material.models import DocMeta
    from rag_concursos.storage import db

    conn = db.conectar(settings.database_url.get_secret_value())
    db.replace_document(conn, DocMeta(1, "Banco de dados", "A", None, "DOC 01.pdf"), "h1", [],
                        [questao("mat-01-1", origem="material", doc_id=1, banca=None, gabarito="C",
                                 comentario="Comentário sintético")])
    db.replace_document(conn, DocMeta(2, "Redes", "M", None, "DOC 02.pdf"), "h2", [], [])
    db.replace_document(conn, DocMeta(3, "Segurança", "B", None, "DOC 03.pdf"), "h3", [], [])
    db.replace_prova_questions(conn, "p1", [
        questao("prv-p1-1", doc_id=1, banca="FGV"),
        questao("prv-p1-2", doc_id=2, banca="CESPE", status="preliminar", gabarito="B",
                comentario="Comentário da preliminar"),
        questao("prv-p1-3", doc_id=None, banca="FGV"),
        questao("prv-p1-4", doc_id=1, banca="VUNESP", status="anulada"),
        questao("prv-p1-5", doc_id=2, banca="FGV", status="incompleta", gabarito=None),
        questao("prv-p1-6", doc_id=3, banca="CESGRANRIO", gabarito=None),
    ])
    conn.close()


@pytest.fixture
def settings(tmp_path):
    from rag_concursos.config import Settings

    import banco_teste

    s = Settings(data_dir=tmp_path / "data", database_url=banco_teste.novo_banco_url())
    _semear(s)
    return s
