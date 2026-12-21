from rag_concursos.material.models import Chunk, DocMeta, Question
from rag_concursos.storage import db
from banco_teste import novo_banco

META = DocMeta(1, "SQL", "A", 21, "a.pdf")


def ck(i, doc=1):
    return Chunk(f"{doc:02d}-s2-{i:03d}", doc, "SQL", "A", "Teoria essencial", 3, 3, f"t{i}")


Q = Question("mat-01-01", "material", 1, "FGV", None, None, "E?", {"A": "a", "B": "b"}, "A", "c", "ok", [])


def test_replace_document_substitui_e_retorna_antigos():
    conn = novo_banco()
    db.replace_document(conn, META, "h1", [ck(1), ck(2)], [Q])
    old = db.replace_document(conn, META, "h2", [ck(3)], [Q])
    assert sorted(old) == ["01-s2-001", "01-s2-002"]
    assert list(db.load_chunks(conn)) == ["01-s2-003"]
    assert db.get_doc_hashes(conn) == {1: "h2"}
    assert db.load_questions(conn, "material")[0].alternativas == {"A": "a", "B": "b"}
    assert db.load_questions(conn, "prova") == []


def test_delete_document():
    conn = novo_banco()
    db.replace_document(conn, META, "h1", [ck(1)], [Q])
    db.replace_document(conn, DocMeta(8, "Seg", "A", 9, "b.pdf"), "h8", [ck(1, doc=8)], [])
    assert db.delete_document(conn, 1) == ["01-s2-001"]
    assert db.get_doc_hashes(conn) == {8: "h8"}
    assert db.load_questions(conn) == []


def test_cache():
    conn = novo_banco()
    assert db.cache_get(conn, "k") is None
    db.cache_put(conn, "k", "v")
    db.cache_put(conn, "k", "v2")
    assert db.cache_get(conn, "k") == "v2"


def test_preparar_e_idempotente():
    conn = novo_banco()
    db.preparar(conn)
    db.preparar(conn)
    assert conn.execute("SELECT count(*) AS n FROM documentos").fetchone()["n"] == 0
    conn.close()


def _qp(pid, n):
    return Question(f"prv-{pid}-{n:02d}", "prova", None, "B", "O", "2025", "E?", {"A": "a"}, "A", None, "ok", [])


def test_replace_prova_questions_nao_toca_outras_provas_nem_material():
    conn = novo_banco()
    db.replace_document(conn, META, "h1", [ck(1)], [Q])
    db.replace_prova_questions(conn, "x-1", [_qp("x-1", 1), _qp("x-1", 2)])
    db.replace_prova_questions(conn, "x-10", [_qp("x-10", 1)])
    db.replace_prova_questions(conn, "x-1", [_qp("x-1", 3)])
    ids = [q.id for q in db.load_questions(conn)]
    assert ids == ["mat-01-01", "prv-x-1-03", "prv-x-10-01"]


def test_replace_prova_questions_id_prefixo_de_outro_e_underscore():
    conn = novo_banco()
    db.replace_prova_questions(conn, "x-1", [_qp("x-1", 1)])
    db.replace_prova_questions(conn, "aXb", [_qp("aXb", 1)])
    db.replace_prova_questions(conn, "x", [_qp("x", 1)])
    db.replace_prova_questions(conn, "x", [_qp("x", 2)])
    db.replace_prova_questions(conn, "a_b", [_qp("a_b", 1)])
    db.replace_prova_questions(conn, "a_b", [_qp("a_b", 2)])
    assert [q.id for q in db.load_questions(conn)] == [
        "prv-aXb-01", "prv-a_b-02", "prv-x-02", "prv-x-1-01"]


def test_classificacoes_e_load_questions():
    conn = novo_banco()
    P = Question("prv-x-01", "prova", None, None, None, None, "E?", {"A": "a"}, "A", None, "ok", [])
    db.replace_prova_questions(conn, "x", [P])
    db.replace_document(conn, META, "h1", [], [Q])
    assert db.load_classificacoes(conn) == {}
    db.save_classificacao(conn, "prv-x-01", 3, "alta", "m")
    db.save_classificacao(conn, "prv-x-01", None, "baixa", "m")
    assert db.load_classificacoes(conn) == {"prv-x-01": None}
    db.save_classificacao(conn, "prv-x-01", 3, "alta", "m")
    assert db.load_questions(conn, "prova")[0].doc_id == 3
    assert db.load_questions(conn, "material")[0].doc_id == 1


def test_load_temas():
    conn = novo_banco()
    db.replace_document(conn, META, "h1", [ck(1)], [])
    db.replace_document(conn, DocMeta(2, "Modelagem", "M", 5, "b.pdf"), "h2", [ck(1, doc=2)], [])
    assert db.load_temas(conn) == {1: ("SQL", "A"), 2: ("Modelagem", "M")}
