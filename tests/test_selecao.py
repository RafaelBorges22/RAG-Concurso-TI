import json
import random

import pytest
from conftest import questao

from rag_concursos.estudo.selecao import Filtros, cotas, distribuicao_real, elegivel, selecionar


def ids(qs):
    return [q.id for q in qs]


def sel(qs, respondidas=None, em_revisao=None, seed=1, **kw):
    return selecionar(qs, Filtros(**kw), respondidas or set(), em_revisao or [], random.Random(seed))


def test_elegivel():
    assert elegivel(questao(status="ok")) and elegivel(questao(status="preliminar"))
    assert not elegivel(questao(status="anulada", gabarito=None))
    assert not elegivel(questao(status="incompleta"))
    assert not elegivel(questao(gabarito="E", alternativas={"A": "x", "B": "y"}))


def test_anulada_e_incompleta_nunca_entram():
    qs = [questao("a"), questao("b", status="anulada", gabarito=None), questao("c", status="incompleta")]
    assert ids(sel(qs, quantidade=10)) == ["a"]


def test_filtro_por_doc_banca_e_origem():
    qs = [
        questao("a", doc_id=1, banca="FGV"),
        questao("b", doc_id=2, banca="FGV"),
        questao("c", doc_id=1, banca="CESPE"),
        questao("d", doc_id=1, banca="FGV", origem="material"),
    ]
    assert sorted(ids(sel(qs, doc_ids=(1,)))) == ["a", "c", "d"]
    assert sorted(ids(sel(qs, bancas=("fgv",)))) == ["a", "b", "d"]
    assert ids(sel(qs, origens=("material",))) == ["d"]


def test_sem_tema_so_entra_sem_filtro_de_doc():
    qs = [questao("a", doc_id=None), questao("b", doc_id=1)]
    assert sorted(ids(sel(qs))) == ["a", "b"]
    assert ids(sel(qs, doc_ids=(1,))) == ["b"]


def test_menos_questoes_que_o_pedido_devolve_as_que_ha():
    qs = [questao(f"q{i}") for i in range(3)]
    assert len(sel(qs, quantidade=10)) == 3


def test_nenhuma_questao_levanta_value_error():
    with pytest.raises(ValueError, match="Nenhuma questão"):
        sel([questao("a", status="anulada", gabarito=None)])


def test_quantidade_invalida():
    for n in (0, 101):
        with pytest.raises(ValueError):
            sel([questao("a")], quantidade=n)


def test_prefere_nao_respondidas():
    qs = [questao(f"q{i}") for i in range(5)]
    r = sel(qs, respondidas={"q0", "q1", "q2"}, quantidade=2)
    assert sorted(ids(r)) == ["q3", "q4"]


def test_completa_com_respondidas_quando_faltam_novas():
    qs = [questao(f"q{i}") for i in range(5)]
    r = sel(qs, respondidas={"q0", "q1", "q2"}, quantidade=4)
    assert {"q3", "q4"} <= set(ids(r))
    assert len(r) == 4 and len(set(ids(r))) == 4


def test_mesma_semente_mesma_selecao():
    qs = [questao(f"q{i}") for i in range(20)]
    assert ids(sel(qs, seed=7, quantidade=5)) == ids(sel(qs, seed=7, quantidade=5))


def test_cotas_maior_resto():
    assert cotas({1: 0.5, 2: 0.3, 3: 0.2}, 10) == {1: 5, 2: 3, 3: 2}
    assert cotas({1: 0.5, 2: 0.3, 3: 0.2}, 3) == {1: 1, 2: 1, 3: 1}
    assert cotas({1: 0.5, 2: 0.5}, 3) == {1: 2, 2: 1}


def test_distribuicao_real_conta_provas_de_qualquer_status():
    qs = [
        questao("a", doc_id=1),
        questao("b", doc_id=1),
        questao("c", doc_id=1, status="incompleta"),
        questao("d", doc_id=2),
        questao("e", doc_id=1, origem="material"),
        questao("f", doc_id=None),
    ]
    assert distribuicao_real(qs) == {1: 0.75, 2: 0.25}
    assert distribuicao_real([]) == {}


def test_selecao_com_distribuicao_real_respeita_cotas():
    qs = [questao(f"a{i}", doc_id=1) for i in range(8)] + [questao(f"b{i}", doc_id=2) for i in range(8)]
    # as questões x* também são de prova (origem padrão), então contam na proporção
    qs += [questao(f"x{i}", doc_id=1) for i in range(8)]  # DOC 1: 16, DOC 2: 8 → 2/3 e 1/3
    r = sel(qs, quantidade=3, distribuicao_real=True)
    docs = [q.doc_id for q in r]
    assert docs.count(1) == 2 and docs.count(2) == 1
    qs2 = [questao(f"a{i}", doc_id=1) for i in range(12)] + [questao(f"b{i}", doc_id=2) for i in range(4)]
    r2 = sel(qs2, quantidade=4, distribuicao_real=True)
    assert [q.doc_id for q in r2].count(1) == 3 and [q.doc_id for q in r2].count(2) == 1


def test_distribuicao_real_completa_quando_tema_nao_tem_questoes():
    qs = [questao(f"a{i}", doc_id=1) for i in range(3)]
    qs += [questao(f"b{i}", doc_id=2, status="incompleta") for i in range(3)]
    qs += [questao("b9", doc_id=2)]
    qs += [questao("s0", doc_id=None), questao("s1", doc_id=None)]
    r = sel(qs, quantidade=4, distribuicao_real=True)
    assert len(r) == 4 and len(set(ids(r))) == 4
    assert "b9" in ids(r)


def test_somente_revisao_segue_a_ordem_da_revisao():
    qs = [questao("q1"), questao("q2"), questao("q3")]
    assert ids(sel(qs, em_revisao=["q3", "q1"], somente_revisao=True)) == ["q3", "q1"]


def test_somente_revisao_ignora_questao_que_virou_incompleta():
    qs = [questao("q1", status="incompleta"), questao("q2")]
    assert ids(sel(qs, em_revisao=["q1", "q2"], somente_revisao=True)) == ["q2"]
    with pytest.raises(ValueError, match="Nenhuma questão"):
        sel(qs, em_revisao=["q1"], somente_revisao=True)


def test_filtros_to_dict():
    d = Filtros(doc_ids=(1, 2), bancas=("FGV",)).to_dict()
    assert d["doc_ids"] == [1, 2] and d["bancas"] == ["FGV"] and d["origens"] is None
    json.dumps(d)
