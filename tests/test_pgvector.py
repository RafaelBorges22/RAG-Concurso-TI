"""Busca vetorial no Postgres (pgvector) no lugar do índice NumPy em arquivo."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from banco_teste import novo_banco_url
from conftest import FakeEmbedder

from rag_concursos.index.hybrid import build_retriever
from rag_concursos.ingest import ingest_documents
from rag_concursos.material.models import Chunk, DocMeta
from rag_concursos.storage import db

REFERENCIA = Path(__file__).parent / "dados" / "ranking_referencia.json"


def _gravar(conn, vetores: dict[str, np.ndarray]) -> None:
    chunks = [Chunk(i, 1, "T", "A", "Teoria essencial", 1, 1, f"texto {i}") for i in vetores]
    db.replace_document(conn, DocMeta(1, "T", "A", None, "x.pdf"), "h", chunks, [],
                        np.array(list(vetores.values()), dtype=np.float32))


def _normalizado(v):
    return v / np.linalg.norm(v)


def test_busca_vetorial_igual_ao_produto_escalar(conn):
    rng = np.random.default_rng(42)
    ids = [f"t{i:03d}" for i in range(50)]
    V = np.array([_normalizado(rng.normal(size=16)) for _ in ids], dtype=np.float32)
    _gravar(conn, dict(zip(ids, V)))
    for _ in range(10):
        q = _normalizado(rng.normal(size=16)).astype(np.float32)
        esperado = [ids[i] for i in np.argsort(-(V @ q))[:20]]
        obtido = db.buscar_vetores(conn, q, 20, None)
        assert [i for i, _ in obtido] == esperado
        assert obtido[0][1] == pytest.approx(float(V[ids.index(esperado[0])] @ q), abs=1e-5)


def test_permitidos_filtra_no_banco(conn):
    _gravar(conn, {"a": np.array([1, 0], np.float32), "b": np.array([0.9, 0.1], np.float32),
                   "c": np.array([0, 1], np.float32)})
    assert [i for i, _ in db.buscar_vetores(conn, np.array([1, 0], np.float32), 5, {"a", "c"})] == ["a", "c"]


def _docs(tmp_path, docs_dir):
    d = tmp_path / "docs"
    d.mkdir()
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    return d


def test_troca_de_modelo_reprocessa_tudo(conn, tmp_path, docs_dir):
    d = _docs(tmp_path, docs_dir)
    x, y = FakeEmbedder(), FakeEmbedder()
    x.nome, y.nome = "x", "y"
    assert ingest_documents(d, conn, x).processados == [1]
    assert ingest_documents(d, conn, x).ignorados == [1]
    assert ingest_documents(d, conn, y).processados == [1]
    assert db.modelo_do_indice(conn) == "y"


def test_retriever_sem_ingest_da_erro_amigavel(conn):
    with pytest.raises(RuntimeError, match="Rode `rag ingest` primeiro"):
        build_retriever(lambda: db.conectar(novo_banco_url()), FakeEmbedder())


@pytest.mark.slow
def test_ranking_igual_ao_de_antes(conn, docs_dir):
    from rag_concursos.config import Settings
    from rag_concursos.index.embedder import E5Embedder

    emb = E5Embedder(Settings(_env_file=None).embedding_model)
    ingest_documents(docs_dir, conn, emb)
    r = build_retriever(lambda: db.conectar(novo_banco_url()), emb)
    for item in json.loads(REFERENCIA.read_text(encoding="utf-8")):
        q = emb.embed_query(item["pergunta"])
        obtido = db.buscar_vetores(conn, q, 20, None)
        pontos = dict(zip(item["vetorial"], item["pontos"]))
        for pos, ((oid, opts), eid) in enumerate(zip(obtido, item["vetorial"])):
            # só aceita troca de posição entre itens empatados (diferença de arredondamento float32)
            assert oid == eid or abs(pontos[eid] - opts) < 1e-6, (item["pergunta"][:60], pos, oid, eid)
        assert [h.chunk.id for h in r.search(item["pergunta"], k=5)] == item["hibrida"], item["pergunta"][:60]
