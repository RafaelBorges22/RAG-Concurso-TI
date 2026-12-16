from rag_concursos.material.models import Chunk, DocMeta, Question
from rag_concursos.storage import db

META = DocMeta(1, "SQL", "A", 21, "a.pdf")


def ck(i, doc=1):
    return Chunk(f"{doc:02d}-s2-{i:03d}", doc, "SQL", "A", "Teoria essencial", 3, 3, f"t{i}")


Q = Question("mat-01-01", "material", 1, "FGV", None, None, "E?", {"A": "a", "B": "b"}, "A", "c", "ok", [])


def test_replace_document_substitui_e_retorna_antigos():
    conn = db.connect(":memory:")
    db.replace_document(conn, META, "h1", [ck(1), ck(2)], [Q])
    old = db.replace_document(conn, META, "h2", [ck(3)], [Q])
    assert sorted(old) == ["01-s2-001", "01-s2-002"]
    assert list(db.load_chunks(conn)) == ["01-s2-003"]
    assert db.get_doc_hashes(conn) == {1: "h2"}
    assert db.load_questions(conn, "material")[0].alternativas == {"A": "a", "B": "b"}
    assert db.load_questions(conn, "prova") == []


def test_delete_document():
    conn = db.connect(":memory:")
    db.replace_document(conn, META, "h1", [ck(1)], [Q])
    db.replace_document(conn, DocMeta(8, "Seg", "A", 9, "b.pdf"), "h8", [ck(1, doc=8)], [])
    assert db.delete_document(conn, 1) == ["01-s2-001"]
    assert db.get_doc_hashes(conn) == {8: "h8"}
    assert db.load_questions(conn) == []


def test_cache():
    conn = db.connect(":memory:")
    assert db.cache_get(conn, "k") is None
    db.cache_put(conn, "k", "v")
    db.cache_put(conn, "k", "v2")
    assert db.cache_get(conn, "k") == "v2"


def test_connect_cria_pasta(tmp_path):
    conn = db.connect(tmp_path / "sub" / "rag.db")
    assert (tmp_path / "sub" / "rag.db").exists()
    conn.close()
