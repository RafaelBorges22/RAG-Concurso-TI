import json

import pytest

from rag_concursos.classificacao import classificar_pendentes
from rag_concursos.llm.client import LLMUnavailable
from rag_concursos.material.models import DocMeta, Question
from rag_concursos.storage import db
from banco_teste import novo_banco


def _conn(n=3, incompletas=()):
    conn = novo_banco()
    for i, tema in ((1, "SQL"), (2, "Redes")):
        conn.execute("INSERT INTO documentos VALUES (%s, %s, 'A', NULL, 'x.pdf', 'h')", (i, tema))
    conn.commit()
    qs = [
        Question(f"prv-p1-{i:02d}", "prova", None, "FGV", None, None, f"Enunciado sintético {i}",
                 {"A": "a", "B": "b"}, "A", None, "incompleta" if i in incompletas else "ok", [])
        for i in range(1, n + 1)
    ]
    db.replace_prova_questions(conn, "p1", qs)
    return conn, qs


def _r(doc, conf="alta"):
    return json.dumps({"doc": doc, "confianca": conf})


def test_classifica_e_persiste(fake_llm_cls):
    conn, _ = _conn(2)
    llm = fake_llm_cls([_r(1), _r(2, "media")])
    progresso = []
    r = classificar_pendentes(conn, llm, "m", progresso=lambda f, t: progresso.append((f, t)))
    assert (r.feitas, r.pendentes, r.geral, r.interrompido) == (2, 0, 0, False)
    assert db.load_classificacoes(conn) == {"prv-p1-01": 1, "prv-p1-02": 2}
    assert conn.execute("SELECT modelo FROM classificacoes").fetchone()["modelo"] == "m"
    assert progresso == [(1, 2), (2, 2)]
    assert "DOC 01 – SQL" in llm.chamadas[0][1] and "DOC 02 – Redes" in llm.chamadas[0][1]
    assert [q.doc_id for q in db.load_questions(conn, "prova")] == [1, 2]


def test_baixa_confianca_vira_geral(fake_llm_cls):
    conn, _ = _conn(1)
    r = classificar_pendentes(conn, fake_llm_cls([_r(1, "baixa")]), "m")
    assert r.geral == 1
    assert db.load_classificacoes(conn) == {"prv-p1-01": None}
    assert conn.execute("SELECT confianca FROM classificacoes").fetchone()["confianca"] == "baixa"
    assert db.load_questions(conn, "prova")[0].doc_id is None


def test_json_invalido_vira_geral(fake_llm_cls):
    conn, _ = _conn(3)
    r = classificar_pendentes(conn, fake_llm_cls(["não sei", _r(99), _r(0)]), "m")
    assert r.geral == 3 and r.feitas == 3
    assert set(db.load_classificacoes(conn).values()) == {None}
    confs = [x["confianca"] for x in conn.execute("SELECT confianca FROM classificacoes ORDER BY questao_id")]
    assert confs[0] == "invalida"


def test_json_em_bloco_de_codigo(fake_llm_cls):
    conn, _ = _conn(1)
    classificar_pendentes(conn, fake_llm_cls(['```json\n{"doc": 2, "confianca": "média"}\n```']), "m")
    assert db.load_classificacoes(conn) == {"prv-p1-01": 2}
    assert conn.execute("SELECT confianca FROM classificacoes").fetchone()["confianca"] == "media"


def test_pula_ja_classificadas_e_incompletas(fake_llm_cls):
    conn, _ = _conn(3, incompletas={2})
    db.save_classificacao(conn, "prv-p1-01", 1, "alta", "m")
    llm = fake_llm_cls([_r(2)])
    r = classificar_pendentes(conn, llm, "m")
    assert len(llm.chamadas) == 1
    assert (r.feitas, r.pendentes) == (1, 0)
    assert "prv-p1-02" not in db.load_classificacoes(conn)


def test_interrompe_em_llm_unavailable_e_retoma(fake_llm_cls):
    conn, _ = _conn(3)

    class Quebra(fake_llm_cls):
        def complete(self, system, user):
            if len(self.chamadas) == 1:
                self.chamadas.append((system, user))
                raise LLMUnavailable("cota")
            return super().complete(system, user)

    r = classificar_pendentes(conn, Quebra([_r(1)]), "m")
    assert r.interrompido and r.feitas == 1 and r.pendentes == 2
    assert "prv-p1-02" in r.motivo and "cota" in r.motivo
    assert len(db.load_classificacoes(conn)) == 1
    r2 = classificar_pendentes(conn, fake_llm_cls([_r(2), _r(2)]), "m")
    assert not r2.interrompido and r2.feitas == 2 and r2.pendentes == 0


def test_limite(fake_llm_cls):
    conn, _ = _conn(3)
    r = classificar_pendentes(conn, fake_llm_cls([_r(1)]), "m", limite=1)
    assert (r.feitas, r.pendentes) == (1, 2)


def test_sem_documentos_falha_antes_do_llm(fake_llm_cls):
    conn, _ = _conn(1)
    conn.execute("DELETE FROM documentos")
    llm = fake_llm_cls([_r(1)])
    with pytest.raises(ValueError, match="rag ingest"):
        classificar_pendentes(conn, llm, "m")
    assert llm.chamadas == [] and db.load_classificacoes(conn) == {}


def test_reimportar_mantem_classificacao(fake_llm_cls):
    conn, qs = _conn(1)
    classificar_pendentes(conn, fake_llm_cls([_r(2)]), "m")
    db.replace_prova_questions(conn, "p1", qs)
    assert db.load_questions(conn, "prova")[0].doc_id == 2
