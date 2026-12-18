from rag_concursos.answer import RECUSA, answer_question, build_user_prompt
from rag_concursos.llm.client import LLMUnavailable
from rag_concursos.storage import db


def test_citacoes_validas_e_invalidas(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["UNION ALL mantém duplicatas [1][7]. Já UNION remove [1]."])
    a = answer_question("union all", retriever_doc01, llm, db.connect(":memory:"))
    assert [c.n for c in a.citacoes] == [1] and not a.sem_citacao and not a.recusou
    assert a.citacoes[0].label().startswith("DOC 01, p. ")


def test_sem_citacao_marcada(retriever_doc01, fake_llm_cls):
    a = answer_question("union all", retriever_doc01, fake_llm_cls(["Resposta solta."]), db.connect(":memory:"))
    assert a.sem_citacao


def test_recusa_do_modelo(retriever_doc01, fake_llm_cls):
    a = answer_question("receita de bolo", retriever_doc01, fake_llm_cls([RECUSA]), db.connect(":memory:"))
    assert a.recusou and not a.sem_citacao


def test_sem_trechos_recusa_sem_chamar_llm(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["não deveria"])
    a = answer_question("x", retriever_doc01, llm, db.connect(":memory:"), doc_ids=[24])
    assert a.texto == RECUSA and a.recusou and llm.chamadas == []


def test_cache_evita_segunda_chamada(retriever_doc01, fake_llm_cls):
    conn = db.connect(":memory:")
    llm = fake_llm_cls(["ok [1]", "outra"])
    answer_question("Union  ALL?", retriever_doc01, llm, conn)
    a = answer_question("union all?", retriever_doc01, llm, conn)
    assert a.texto == "ok [1]" and len(llm.chamadas) == 1 and a.citacoes[0].n == 1


def test_falha_do_llm_nao_vai_para_cache(retriever_doc01, fake_llm_cls):
    import pytest

    conn = db.connect(":memory:")
    with pytest.raises(LLMUnavailable):
        answer_question("union", retriever_doc01, fake_llm_cls(LLMUnavailable("x")), conn)
    assert answer_question("union", retriever_doc01, fake_llm_cls(["ok [1]"]), conn).texto == "ok [1]"


def test_prompt_rotula_trechos(retriever_doc01):
    hits = retriever_doc01.search("union", k=2)
    p = build_user_prompt("Pergunta?", hits)
    assert p.startswith("Trechos:\n\n[1] (DOC 01, p. ") and p.endswith("Pergunta: Pergunta?")
    assert "\n\n[2] (DOC 01, p. " in p


def test_citacao_no_formato_gpt_oss_vira_colchete(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["UNION remove duplicatas【1†L31-L33】 e UNION ALL não【1†L2-L4】【9†L1】."])
    a = answer_question("union all", retriever_doc01, llm, db.connect(":memory:"))
    assert [c.n for c in a.citacoes] == [1] and not a.sem_citacao
    assert a.texto == "UNION remove duplicatas [1] e UNION ALL não [1] [9]."


def test_citacao_gpt_oss_sem_adaga_vira_colchete(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["UNION remove duplicatas【1】 e UNION ALL não【2】."])
    a = answer_question("union all", retriever_doc01, llm, db.connect(":memory:"))
    assert a.texto == "UNION remove duplicatas [1] e UNION ALL não [2]."
    assert [c.n for c in a.citacoes] == [1, 2] and not a.sem_citacao
