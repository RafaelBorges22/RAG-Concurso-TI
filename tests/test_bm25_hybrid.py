from rag_concursos.index.bm25 import BM25Index, tokenize
from rag_concursos.index.hybrid import HybridRetriever, rrf_fuse
from rag_concursos.material.models import Chunk


def test_bm25_ignora_acento_e_caixa():
    idx = BM25Index([("x", "Normalização e formas normais"), ("y", "UNION ALL mantém duplicatas"),
                     ("z", "LGPD e dados pessoais")])
    assert idx.search("normalizacao", 1)[0][0] == "x"
    assert idx.search("diferença entre union e Union All", 1)[0][0] == "y"
    assert idx.search("lgpd", 1)[0][0] == "z"
    assert idx.search("lgpd", 3, allowed={"x"}) == []


def test_tokenize_remove_stopwords():
    assert tokenize("A diferença entre UNION e UNION ALL") == ["diferenca", "union", "union", "all"]


def test_rrf_prefere_consenso():
    fused = rrf_fuse([["a", "b", "c"], ["b", "c", "a"]])
    assert fused[0][0] == "b"


def test_hybrid_filtros(fake_embedder):
    chunks = {c.id: c for c in [
        Chunk("01-s2-001", 1, "SQL", "A", "Teoria essencial", 3, 3, "UNION ALL mantém duplicatas"),
        Chunk("01-s7-001", 1, "SQL", "A", "Checklist", 23, 23, "revisar joins"),
        Chunk("08-s2-001", 8, "Seg", "A", "Teoria essencial", 5, 5, "Diffie-Hellman e man-in-the-middle"),
    ]}
    ids = list(chunks)
    vetores = dict(zip(ids, fake_embedder.embed_passages([chunks[i].texto for i in ids])))

    def buscar(q, k, permitidos):  # a busca vetorial de verdade (pgvector) tem testes em test_pgvector.py
        pontos = sorted(((i, float(v @ q)) for i, v in vetores.items() if permitidos is None or i in permitidos),
                        key=lambda x: -x[1])
        return pontos[:k]

    r = HybridRetriever(chunks, buscar, BM25Index([(i, chunks[i].texto) for i in ids]), fake_embedder)
    assert r.search("union all", k=1)[0].chunk.id == "01-s2-001"
    assert {h.chunk.doc_id for h in r.search("x", doc_ids=[8])} == {8}
    assert {h.chunk.secao for h in r.search("x", secoes=["Checklist"])} == {"Checklist"}
    assert r.search("x", doc_ids=[24]) == []
