import shutil

from rag_concursos.ingest import ingest_documents
from rag_concursos.storage import db
from banco_teste import novo_banco

DOC01, DOC08 = "DOC 01 - SQL e SGBDs.pdf", "DOC 08 - Segurança da informação.pdf"


def setup(tmp_path, docs_dir, nomes):
    d = tmp_path / "docs"
    d.mkdir()
    for n in nomes:
        shutil.copy(docs_dir / n, d / n)
    return d


def test_segunda_ingestao_ignora(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01])
    conn = novo_banco()
    assert ingest_documents(d, conn, fake_embedder).processados == [1]
    assert ingest_documents(d, conn, fake_embedder).ignorados == [1]
    assert len(db.load_questions(conn, "material")) == 10


def test_reingestao_substitui_trechos(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08])
    conn = novo_banco()
    ingest_documents(d, conn, fake_embedder)
    antes = len(db.load_chunks(conn))
    conn.execute("UPDATE documentos SET hash='velho' WHERE doc_id=1")  # simula edição
    rep = ingest_documents(d, conn, fake_embedder)
    assert rep.processados == [1] and len(db.load_chunks(conn)) == antes


def test_doc_removido_da_pasta(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08])
    conn = novo_banco()
    ingest_documents(d, conn, fake_embedder)
    (d / DOC08).unlink()
    assert ingest_documents(d, conn, fake_embedder).removidos == [8]
    assert {c.doc_id for c in db.load_chunks(conn).values()} == {1}


def test_troca_de_modelo_reprocessa_tudo(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01])
    conn = novo_banco()
    ingest_documents(d, conn, fake_embedder)
    fake_embedder.nome = "outro"
    assert ingest_documents(d, conn, fake_embedder).processados == [1]
    assert db.modelo_do_indice(conn) == "outro"


def test_ingest_inclui_contribuicoes_e_remove_as_revertidas(tmp_path, docs_dir, fake_embedder):
    from test_contribuicoes_leitor import ID, contribuicao

    d = setup(tmp_path, docs_dir, [DOC01])
    contrib = tmp_path / "contrib"
    pasta = contribuicao(contrib)
    conn = novo_banco()
    rep = ingest_documents(d, conn, fake_embedder, contribuicoes_dir=contrib)
    assert rep.processados == [1, ID] and not rep.erros
    trechos = [c for c in db.load_chunks(conn).values() if c.doc_id == ID]
    assert trechos and trechos[0].secao == "GitOps na prática (Fulana)"
    assert ingest_documents(d, conn, fake_embedder, contribuicoes_dir=contrib).ignorados == [1, ID]

    shutil.rmtree(pasta)  # PR revertido no repositório de contribuições
    rep = ingest_documents(d, conn, fake_embedder, contribuicoes_dir=contrib)
    assert rep.removidos == [ID]
    assert {c.doc_id for c in db.load_chunks(conn).values()} == {1}


def test_contribuicao_invalida_vira_erro_sem_derrubar_o_resto(tmp_path, docs_dir, fake_embedder):
    from test_contribuicoes_leitor import contribuicao

    d = setup(tmp_path, docs_dir, [DOC01])
    contrib = tmp_path / "contrib"
    contribuicao(contrib, titulo="")
    conn = novo_banco()
    rep = ingest_documents(d, conn, fake_embedder, contribuicoes_dir=contrib)
    assert rep.processados == [1] and len(rep.erros) == 1 and "titulo" in rep.erros[0]


def test_load_temas_ignora_contribuicoes(tmp_path, docs_dir, fake_embedder):
    from test_contribuicoes_leitor import contribuicao

    d = setup(tmp_path, docs_dir, [DOC01])
    contrib = tmp_path / "contrib"
    contribuicao(contrib)
    conn = novo_banco()
    ingest_documents(d, conn, fake_embedder, contribuicoes_dir=contrib)
    assert list(db.load_temas(conn)) == [1]
