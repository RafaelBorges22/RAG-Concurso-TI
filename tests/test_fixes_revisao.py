"""Testes que reproduzem os achados da revisão final."""
import shutil

import numpy as np
import pytest
from typer.testing import CliRunner

from rag_concursos.answer import RECUSA, answer_question
from rag_concursos.config import Settings
from rag_concursos.index.vector_store import VectorIndex
from rag_concursos.ingest import ingest_documents
from rag_concursos.llm.client import LLMError, OpenAICompatClient
from rag_concursos.storage import db

DOC01, DOC08 = "DOC 01 - SQL e SGBDs.pdf", "DOC 08 - Segurança da informação.pdf"


def _docs(tmp_path, docs_dir, nomes):
    d = tmp_path / "docs"
    d.mkdir()
    for n in nomes:
        shutil.copy(docs_dir / n, d / n)
    return d


def test_ingest_com_mudanca_limpa_cache(tmp_path, docs_dir, fake_embedder):
    d = _docs(tmp_path, docs_dir, [DOC01, DOC08])
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    db.cache_put(conn, "k", "v")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")  # nada mudou: cache fica
    assert db.cache_get(conn, "k") == "v"
    (d / DOC08).unlink()
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    assert db.cache_get(conn, "k") is None


def test_indice_dessincronizado_e_reconstruido(tmp_path, docs_dir, fake_embedder):
    d = _docs(tmp_path, docs_dir, [DOC01, DOC08])
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    idx, modelo = VectorIndex.load(tmp_path / "idx")
    idx.without({i for i in idx.ids if i.startswith("08-")}).save(tmp_path / "idx", modelo)  # simula queda no meio
    rep = ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    assert rep.processados == [1, 8]
    assert sorted(VectorIndex.load(tmp_path / "idx")[0].ids) == sorted(db.load_chunks(conn))


def test_pdf_invalido_nao_derruba_ingestao(tmp_path, docs_dir, fake_embedder):
    d = _docs(tmp_path, docs_dir, [DOC01])
    (d / "DOC 30 - quebrado.pdf").write_bytes(b"isto nao e um pdf")
    rep = ingest_documents(d, db.connect(":memory:"), fake_embedder, tmp_path / "idx")
    assert rep.processados == [1]
    assert len(rep.erros) == 1 and "DOC 30 - quebrado.pdf" in rep.erros[0]


def test_filtro_secao_ignora_acento_e_caixa(retriever_doc01):
    hits = retriever_doc01.search("join", secoes=["pegadinhas de banca"])
    assert hits and {h.chunk.secao for h in hits} == {"Pegadinhas de banca"}


def test_cli_secao_desconhecida(tmp_path, monkeypatch):
    from rag_concursos import cli

    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(cli.app, ["buscar", "x", "--secao", "Pegadinha"])
    assert r.exit_code == 2 and "Seção desconhecida" in r.output and "Pegadinhas de banca" in r.output


def test_resposta_sem_choices_vira_llm_error(monkeypatch):
    c = OpenAICompatClient("gemini", "http://x", "k", "m")

    class Vazio:
        choices = []

    monkeypatch.setattr(c._client.chat.completions, "create", lambda **kw: Vazio())
    with pytest.raises(LLMError, match="^gemini: "):
        c.complete("s", "u")


def test_llm_providers_aceita_csv(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDERS", "groq, gemini")
    assert Settings(_env_file=None).llm_providers == ["groq", "gemini"]
    monkeypatch.setenv("LLM_PROVIDERS", '["gemini"]')
    assert Settings(_env_file=None).llm_providers == ["gemini"]


@pytest.mark.parametrize("texto,esperado", [
    ("UNION ALL mantém duplicatas [1, 2].", [1, 2]),
    ("Ver [1-3].", [1, 2, 3]),
    ("Ver [2–3] e [1].", [2, 3, 1]),
])
def test_formatos_de_citacao(retriever_doc01, fake_llm_cls, texto, esperado):
    a = answer_question("union all", retriever_doc01, fake_llm_cls([texto]), db.connect(":memory:"))
    assert [c.n for c in a.citacoes] == esperado and not a.sem_citacao


def test_recusa_sem_ponto_e_caixa_diferente(retriever_doc01, fake_llm_cls):
    a = answer_question("bolo", retriever_doc01, fake_llm_cls(["o material não cobre esta pergunta"]),
                        db.connect(":memory:"))
    assert a.recusou and not a.sem_citacao
