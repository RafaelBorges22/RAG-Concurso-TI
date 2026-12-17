from conftest import questao

from rag_concursos.estudo.desempenho import MAX_FOCO, LinhaBanca, LinhaSimulado, LinhaTema, acertou, calcular
from rag_concursos.storage.desempenho_db import RespostaRow, SimuladoRow

TEMAS = {1: ("SQL", "A"), 2: ("Modelagem", "B"), 3: ("Redes", "M")}


def resp(n, qid, correta, simulado_id=None):
    """Resposta coerente com o gabarito padrão "A" de `questao` (certa → "A", errada → "B")."""
    return RespostaRow(n, simulado_id, qid, "A" if correta else "B", correta, "2026-01-01T00:00:00+00:00")


def banco(*qs):
    return {q.id: q for q in qs}


def respostas_do_tema(prefixo, doc_id, acertos, total, inicio=1):
    """Questões e respostas sintéticas de um tema: `acertos` certas em `total`."""
    qs = [questao(f"{prefixo}{i}", doc_id=doc_id) for i in range(total)]
    rs = [resp(inicio + i, f"{prefixo}{i}", i < acertos) for i in range(total)]
    return qs, rs


def test_totais_e_por_tema():
    qs = banco(questao("a", doc_id=1), questao("b", doc_id=1), questao("c", doc_id=2))
    rs = [resp(1, "a", True), resp(2, "a", False), resp(3, "b", True), resp(4, "c", False)]
    d = calcular(rs, [], qs, TEMAS)
    assert (d.respondidas, d.acertos) == (4, 2)
    assert [(t.doc_id, t.tema, t.prioridade, t.respondidas, t.acertos) for t in d.por_tema] == [
        (1, "SQL", "A", 3, 2), (2, "Modelagem", "B", 1, 0)]


def test_sem_tema_vai_para_geral_por_ultimo():
    qs = banco(questao("a", doc_id=None), questao("b", doc_id=3), questao("c", doc_id=99))
    rs = [resp(1, "a", True), resp(2, "b", True), resp(3, "c", False)]
    d = calcular(rs, [], qs, TEMAS)
    assert [(t.doc_id, t.tema, t.prioridade) for t in d.por_tema] == [
        (3, "Redes", "M"), (99, "DOC 99", None), (None, "Geral", None)]


def test_por_banca_em_ordem_alfabetica_e_sem_banca():
    qs = banco(questao("a", banca="FGV"), questao("b", banca="Cebraspe"), questao("c", banca=None))
    rs = [resp(1, "a", True), resp(2, "b", False), resp(3, "c", True), resp(4, "c", False)]
    d = calcular(rs, [], qs, TEMAS)
    assert d.por_banca == [LinhaBanca("Cebraspe", 1, 0), LinhaBanca("FGV", 1, 1),
                           LinhaBanca("Sem banca", 2, 1)]


def test_resposta_de_questao_removida_e_ignorada():
    qs = banco(questao("a", doc_id=1))
    rs = [resp(1, "a", True), resp(2, "sumiu", True)]
    d = calcular(rs, [], qs, TEMAS)
    assert (d.respondidas, d.acertos) == (1, 1)
    assert sum(t.respondidas for t in d.por_tema) == 1
    assert sum(b.respondidas for b in d.por_banca) == 1


def test_historico_por_simulado():
    qs = banco(questao("a"), questao("b"), questao("c"))
    sims = [SimuladoRow(2, "2026-01-02", {}, ["c"]), SimuladoRow(1, "2026-01-01", {}, ["a", "b", "c"])]
    rs = [resp(1, "a", True, 1), resp(2, "b", False, 1), resp(3, "c", True, None)]
    d = calcular(rs, sims, qs, TEMAS)
    assert [(h.id, h.criado_em, h.total, h.respondidas, h.acertos) for h in d.historico] == [
        (1, "2026-01-01", 3, 2, 1), (2, "2026-01-02", 1, 0, 0)]


def test_foco_cruza_acerto_e_prioridade():
    q1, r1 = respostas_do_tema("a", 1, 2, 5, 1)
    q2, r2 = respostas_do_tema("b", 2, 0, 5, 10)
    q3, r3 = respostas_do_tema("c", 3, 2, 5, 20)
    d = calcular(r1 + r2 + r3, [], banco(*q1, *q2, *q3), TEMAS)
    assert [(i.doc_id, round(i.score, 2)) for i in d.foco] == [(1, 1.8), (3, 1.2), (2, 1.0)]
    assert d.foco[0].tema == "SQL" and d.foco[0].prioridade == "A" and d.foco[0].respondidas == 5


def test_foco_exige_minimo_de_respostas():
    qs, rs = respostas_do_tema("a", 1, 0, 4)
    assert calcular(rs, [], banco(*qs), TEMAS).foco == []


def test_foco_ignora_tema_acima_do_limiar():
    qs, rs = respostas_do_tema("a", 1, 4, 5)
    assert calcular(rs, [], banco(*qs), TEMAS).foco == []


def test_foco_limita_a_cinco():
    temas = {i: (f"T{i}", "A") for i in range(1, 9)}
    qs, rs = [], []
    for i in range(1, 9):
        q, r = respostas_do_tema(f"t{i}", i, 0, 5, i * 10)
        qs += q
        rs += r
    d = calcular(rs, [], banco(*qs), temas)
    assert len(d.foco) == MAX_FOCO
    assert [i.doc_id for i in d.foco] == [1, 2, 3, 4, 5]


def test_foco_ignora_geral_e_tema_sem_prioridade():
    q1, r1 = respostas_do_tema("g", None, 0, 5, 1)
    q2, r2 = respostas_do_tema("x", 99, 0, 5, 10)
    q3, r3 = respostas_do_tema("p", 1, 0, 5, 20)
    d = calcular(r1 + r2 + r3, [], banco(*q1, *q2, *q3), {1: ("SQL", "Z")})
    assert d.foco == []


def test_prioridade_com_texto_extra_usa_a_primeira_letra():
    qs, rs = respostas_do_tema("a", 1, 0, 5)
    d = calcular(rs, [], banco(*qs), {1: ("SQL", "A (se houver discursiva)")})
    assert d.por_tema[0].prioridade == "A"
    assert [(i.doc_id, i.prioridade, i.score) for i in d.foco] == [(1, "A", 3.0)]


def test_nao_praticados_so_prioridade_a_com_questoes_elegiveis():
    temas = {1: ("SQL", "A"), 2: ("Só incompletas", "A"), 3: ("Redes", "M"), 4: ("Praticado", "A")}
    qs = [questao("q1", doc_id=1), questao("q2", doc_id=2, status="incompleta"),
          questao("q3", doc_id=3)]
    q4, r4 = respostas_do_tema("p", 4, 5, 5, 1)
    d = calcular(r4, [], banco(*qs, *q4), temas)
    assert d.nao_praticados == [LinhaTema(1, "SQL", "A", 0, 0)]


def test_taxa_none_sem_respostas():
    assert LinhaTema(1, "SQL", "A", 0, 0).taxa is None
    assert LinhaBanca("FGV", 0, 0).taxa is None
    assert LinhaTema(1, "SQL", "A", 4, 3).taxa == 0.75
    assert LinhaSimulado(1, "2026-01-01", 3, 0, 0).taxa is None
    assert LinhaSimulado(1, "2026-01-01", 3, 2, 1).taxa == 0.5


def test_acerto_segue_o_gabarito_atual():
    # "a": gravada como errada, mas o gabarito atual é a letra respondida → acerto.
    # "b": gravada como certa, mas o gabarito mudou → erro.
    # "c": sem gabarito agora (incompleta) → vale o `correta` gravado.
    qs = banco(questao("a", doc_id=1, banca="FGV", gabarito="B"),
               questao("b", doc_id=1, banca="FGV", gabarito="C"),
               questao("c", doc_id=2, banca="CESPE", status="incompleta", gabarito=None))
    rs = [RespostaRow(1, 7, "a", "B", False, "2026-01-01T00:00:00+00:00"),
          RespostaRow(2, 7, "b", "A", True, "2026-01-01T00:00:00+00:00"),
          RespostaRow(3, 7, "c", "D", True, "2026-01-01T00:00:00+00:00")]
    d = calcular(rs, [SimuladoRow(7, "2026-01-01", {}, ["a", "b", "c"])], qs, TEMAS)
    assert (d.respondidas, d.acertos) == (3, 2)
    assert [(t.doc_id, t.acertos) for t in d.por_tema] == [(1, 1), (2, 1)]
    assert [(b.banca, b.acertos) for b in d.por_banca] == [("CESPE", 1), ("FGV", 1)]
    assert [(h.respondidas, h.acertos) for h in d.historico] == [(3, 2)]
    assert acertou(rs[0], qs["a"]) is True
    assert acertou(rs[1], qs["b"]) is False
    assert acertou(rs[2], qs["c"]) is True
