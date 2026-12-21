import psycopg
import pytest
from banco_teste import novo_banco_url

from rag_concursos.storage.desempenho_db import (
    agora_iso, carregar_simulado, criar_simulado, inserir_resposta, listar_respostas,
    listar_simulados, revisao_get, revisao_listar, revisao_remover, revisao_set,
)

T = "2026-12-17T10:00:00+00:00"


def test_criar_e_carregar_simulado_preserva_ordem_e_filtros(conn):
    sid = criar_simulado(conn, {"quantidade": 3, "tema": "Ação"}, ["q3", "q1", "q2"], T)
    s = carregar_simulado(conn, sid)
    assert (s.questao_ids, s.filtros, s.criado_em) == (["q3", "q1", "q2"], {"quantidade": 3, "tema": "Ação"}, T)
    assert listar_simulados(conn) == [s]


def test_carregar_simulado_inexistente_e_none(conn):
    assert carregar_simulado(conn, 99) is None


def test_respostas_por_simulado_e_todas(conn):
    sid = criar_simulado(conn, {}, ["a", "b"], T)
    with conn.transaction():
        inserir_resposta(conn, sid, "a", "A", True, T)
        inserir_resposta(conn, sid, "b", "B", False, T)
        inserir_resposta(conn, None, "c", "C", True, T)
    do_sim = listar_respostas(conn, sid)
    assert [r.questao_id for r in do_sim] == ["a", "b"]
    assert [r.correta for r in do_sim] == [True, False]
    assert all(isinstance(r.correta, bool) for r in do_sim)
    assert len(listar_respostas(conn)) == 3


def test_resposta_duplicada_no_mesmo_simulado_levanta_integrity_error(conn):
    sid = criar_simulado(conn, {}, ["a"], T)
    inserir_resposta(conn, sid, "a", "A", True, T)
    with pytest.raises(psycopg.errors.UniqueViolation):
        inserir_resposta(conn, sid, "a", "B", False, T)


def test_respostas_avulsas_podem_repetir_a_questao(conn):
    inserir_resposta(conn, None, "a", "A", True, T)
    inserir_resposta(conn, None, "a", "B", False, T)
    assert len(listar_respostas(conn)) == 2


def test_revisao_set_get_remover_listar(conn):
    assert revisao_get(conn, "x") is None
    with conn.transaction():
        revisao_set(conn, "y", 1, "2026-12-17T12:00:00+00:00")
        revisao_set(conn, "x", 0, "2026-12-17T11:00:00+00:00")
        revisao_set(conn, "y", 1, "2026-12-17T12:00:00+00:00")
    assert revisao_get(conn, "x") == 0
    assert [(r.questao_id, r.acertos_seguidos) for r in revisao_listar(conn)] == [("x", 0), ("y", 1)]
    with conn.transaction():
        revisao_remover(conn, "x")
    assert revisao_get(conn, "x") is None
    assert [r.questao_id for r in revisao_listar(conn)] == ["y"]


def test_transacao_desfeita_nada_persiste(conn):
    with conn.transaction(force_rollback=True):
        inserir_resposta(conn, None, "a", "A", True, T)
    assert listar_respostas(conn) == []


def test_reabrir_banco_mantem_dados():
    from rag_concursos.storage import db

    url = novo_banco_url()
    c = db.conectar(url)
    sid = criar_simulado(c, {"k": 1}, ["a"], T)
    c.close()
    c2 = db.conectar(url)
    assert carregar_simulado(c2, sid).questao_ids == ["a"]
    c2.close()


def test_agora_iso_e_utc_em_segundos():
    assert agora_iso().endswith("+00:00") and "." not in agora_iso()



def test_ids_de_simulado_vem_da_sequencia(conn):
    a = criar_simulado(conn, {}, ["x"], T)
    b = criar_simulado(conn, {}, ["y"], T)
    assert b > a
