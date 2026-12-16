import shutil

from rag_concursos.index.vector_store import VectorIndex
from rag_concursos.ingest import ingest_documents
from rag_concursos.storage import db

DOC01, DOC08 = "DOC 01 - SQL e SGBDs.pdf", "DOC 08 - Segurança da informação.pdf"


def setup(tmp_path, docs_dir, nomes):
    d = tmp_path / "docs"
    d.mkdir()
    for n in nomes:
        shutil.copy(docs_dir / n, d / n)
    return d


def test_segunda_ingestao_ignora(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01])
    conn = db.connect(":memory:")
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").processados == [1]
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").ignorados == [1]
    assert len(db.load_questions(conn, "material")) == 10


def test_reingestao_substitui_trechos(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08])
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    antes = len(db.load_chunks(conn))
    conn.execute("UPDATE documentos SET hash='velho' WHERE doc_id=1")  # simula edição
    rep = ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    idx, _ = VectorIndex.load(tmp_path / "idx")
    assert rep.processados == [1] and len(db.load_chunks(conn)) == antes
    assert sorted(idx.ids) == sorted(db.load_chunks(conn))


def test_doc_removido_da_pasta(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08])
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    (d / DOC08).unlink()
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").removidos == [8]
    assert {c.doc_id for c in db.load_chunks(conn).values()} == {1}
    idx, _ = VectorIndex.load(tmp_path / "idx")
    assert all(i.startswith("01-") for i in idx.ids)


def test_troca_de_modelo_reprocessa_tudo(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01])
    conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    fake_embedder.nome = "outro"
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").processados == [1]
    assert VectorIndex.load(tmp_path / "idx")[1] == "outro"
