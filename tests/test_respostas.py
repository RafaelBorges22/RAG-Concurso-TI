import pytest
from conftest import questao

from rag_concursos.estudo.respostas import (
    ACERTOS_PARA_SAIR,
    RespostaDuplicada,
    RespostaInvalida,
    questoes_em_revisao,
    registrar_resposta,
)
from rag_concursos.storage import desempenho_db as ddb
from banco_teste import novo_banco

AGORA = "2026-12-17T10:00:00+00:00"


@pytest.fixture
def conn(tmp_path):
    c = novo_banco()
    yield c
    c.close()


def _quatro(**kw):
    return questao(alternativas={l: f"alt {l}" for l in "ABCD"}, **kw)


def test_acerto_fora_da_revisao_nao_cria_revisao(conn):
    q = questao(gabarito="A", comentario="porque sim")
    r = registrar_resposta(conn, q, "A", None, AGORA)
    assert r.correta is True
    assert r.gabarito == "A"
    assert r.comentario == "porque sim"
    assert r.status == "ok"
    assert (r.em_revisao, r.acertos_seguidos) == (False, 0)
    assert ddb.revisao_get(conn, q.id) is None
    assert len(ddb.listar_respostas(conn)) == 1


def test_erro_entra_na_revisao_com_zero(conn):
    q = questao(gabarito="A")
    r = registrar_resposta(conn, q, "B", None, AGORA)
    assert r.correta is False
    assert (r.em_revisao, r.acertos_seguidos) == (True, 0)
    assert ddb.revisao_get(conn, q.id) == 0


def test_sai_da_revisao_apos_dois_acertos_seguidos(conn):
    assert ACERTOS_PARA_SAIR == 2
    q = questao(gabarito="A")
    registrar_resposta(conn, q, "B", None, AGORA)
    r1 = registrar_resposta(conn, q, "A", None, AGORA)
    assert (r1.em_revisao, r1.acertos_seguidos) == (True, 1)
    r2 = registrar_resposta(conn, q, "A", None, AGORA)
    assert (r2.em_revisao, r2.acertos_seguidos) == (False, 2)
    assert ddb.revisao_get(conn, q.id) is None


def test_erro_zera_a_sequencia(conn):
    q = questao(gabarito="A")
    registrar_resposta(conn, q, "B", None, AGORA)
    registrar_resposta(conn, q, "A", None, AGORA)
    r = registrar_resposta(conn, q, "C", None, AGORA)
    assert (r.em_revisao, r.acertos_seguidos) == (True, 0)
    r = registrar_resposta(conn, q, "A", None, AGORA)
    assert (r.em_revisao, r.acertos_seguidos) == (True, 1)
    r = registrar_resposta(conn, q, "A", None, AGORA)
    assert (r.em_revisao, r.acertos_seguidos) == (False, 2)


def test_letra_minuscula_e_normalizada(conn):
    q = questao(gabarito="B")
    r = registrar_resposta(conn, q, " b ", None, AGORA)
    assert r.correta is True
    assert r.alternativa == "B"
    assert ddb.listar_respostas(conn)[0].alternativa == "B"


@pytest.mark.parametrize("letra", ["", "X", "E", "AB"])
def test_letra_invalida_e_recusada_e_nao_grava(conn, letra):
    q = _quatro(gabarito="A")
    with pytest.raises(RespostaInvalida):
        registrar_resposta(conn, q, letra, None, AGORA)
    assert ddb.listar_respostas(conn) == []
    assert ddb.revisao_listar(conn) == []


def test_questao_nao_elegivel_e_recusada(conn):
    for status in ("incompleta", "anulada"):
        q = questao(id=f"q-{status}", status=status, gabarito=None if status == "incompleta" else "A")
        with pytest.raises(RespostaInvalida):
            registrar_resposta(conn, q, "A", None, AGORA)
    assert ddb.listar_respostas(conn) == []
    assert ddb.revisao_listar(conn) == []


def test_resposta_em_dobro_no_simulado_e_recusada_e_nao_conta_duas_vezes(conn):
    q = questao(gabarito="A")
    sid = ddb.criar_simulado(conn, {}, [q.id], AGORA)
    registrar_resposta(conn, q, "B", sid, AGORA)
    assert ddb.revisao_get(conn, q.id) == 0
    with pytest.raises(RespostaDuplicada):
        registrar_resposta(conn, q, "A", sid, AGORA)
    assert len(ddb.listar_respostas(conn, sid)) == 1
    assert ddb.revisao_get(conn, q.id) == 0


def test_questao_fora_do_simulado_e_recusada(conn):
    q1, q2 = questao(id="q1"), questao(id="q2")
    sid = ddb.criar_simulado(conn, {}, [q1.id], AGORA)
    with pytest.raises(RespostaInvalida):
        registrar_resposta(conn, q2, "B", sid, AGORA)
    assert ddb.listar_respostas(conn) == []
    assert ddb.revisao_listar(conn) == []


def test_simulado_inexistente_e_recusado(conn):
    with pytest.raises(RespostaInvalida):
        registrar_resposta(conn, questao(), "B", 999, AGORA)
    assert ddb.listar_respostas(conn) == []
    assert ddb.revisao_listar(conn) == []


def test_resposta_avulsa_pode_repetir(conn):
    q = questao(gabarito="A")
    registrar_resposta(conn, q, "A", None, AGORA)
    registrar_resposta(conn, q, "A", None, AGORA)
    assert len(ddb.listar_respostas(conn)) == 2


def test_questoes_em_revisao_ignora_removidas_e_nao_elegiveis(conn):
    q1 = questao(id="q1", gabarito="A")
    q2 = questao(id="q2", gabarito="A")
    q3 = questao(id="q3", gabarito="A")
    for q in (q1, q2, q3):
        registrar_resposta(conn, q, "B", None, AGORA)
    q3_incompleta = questao(id="q3", status="incompleta", gabarito=None)
    res = questoes_em_revisao(conn, {"q1": q1, "q3": q3_incompleta})
    assert [(q.id, row.acertos_seguidos) for q, row in res] == [("q1", 0)]


def test_transacao_desfaz_resposta_e_revisao_juntas(conn, monkeypatch):
    q = questao("q9")
    sid = ddb.criar_simulado(conn, {}, ["q9"], AGORA)

    def quebrar(*_a, **_k):
        raise RuntimeError("falha no meio")

    monkeypatch.setattr(ddb, "revisao_set", quebrar)
    with pytest.raises(RuntimeError):
        registrar_resposta(conn, q, "B", sid, AGORA)  # errada: tentaria pôr na revisão
    assert ddb.listar_respostas(conn) == [] and ddb.revisao_listar(conn) == []
