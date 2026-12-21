import pytest

from rag_concursos.avaliacao import (acertou, avaliar, consulta_da_questao, extrair_letra, render_markdown,
                                     responder_letra)
from rag_concursos.llm.client import LLMUnavailable
from rag_concursos.material.models import Question
from rag_concursos.storage import db
from banco_teste import novo_banco

ALTS = {"A": "um", "B": "dois", "C": "três", "D": "quatro", "E": "cinco"}


def _q(id_, origem="prova", doc_id=None, banca="FGV", gab="A", status="ok", alts=None):
    return Question(id_, origem, doc_id, banca, None, None, f"Enunciado sintético sobre SQL {id_}",
                    alts or ALTS, gab, None, status, [])


def _conn(provas=(), materiais=(), classif=None):
    conn = novo_banco()
    conn.execute("DELETE FROM questoes")  # o banco de teste é um só: tira as questões do DOC ingerido pela fixture
    db.replace_prova_questions(conn, "p", list(provas))
    with conn.cursor() as cur:
        cur.executemany(db._INSERIR_QUESTAO, [db._linha_questao(q) for q in materiais])
    for qid, doc in (classif or {}).items():
        db.save_classificacao(conn, qid, doc, "alta", "m")
    return conn


def _llm(fake_llm_cls, *letras):
    return fake_llm_cls(list(letras))


def test_responder_letra_extrai_letra(fake_llm_cls):
    q = _q("prv-p-01")
    for resposta, esperado in (("B", "B"), ("Resposta: (C).", "C"), ("A alternativa correta é D", "D"),
                               ("nenhuma", None)):
        assert responder_letra(q, fake_llm_cls([resposta]), None) == esperado


def test_letra_fora_das_alternativas_e_none(fake_llm_cls):
    q = _q("prv-p-01", alts={"A": "a", "B": "b", "C": "c", "D": "d"})
    assert responder_letra(q, fake_llm_cls(["E"]), None) is None


@pytest.mark.parametrize("resposta, esperado", [
    ("Letra B. A justificativa vem do enunciado.", "B"),
    ("A correta é a letra B, pois A e C estão erradas.", "B"),
    ("b", "B"),
    ("(d)", "D"),
    ("A resposta correta é a letra B.", "B"),
    ("Resposta: b", "B"),
    ("C) porque o enunciado pede a exceção.", "C"),
    ("Gabarito - E", "E"),
    ("Penso que seja C, mas talvez D", "D"),
])
def test_extrair_letra_respostas_verbosas(resposta, esperado):
    assert extrair_letra(resposta, _q("prv-p-01")) == esperado


def test_acerto_compara_gabarito_sem_caixa():
    q = _q("prv-p-01", gab="b")
    assert acertou(extrair_letra("B", q), q) and not acertou(None, q)


def test_prompt_com_e_sem_trechos(fake_llm_cls, retriever_doc01):
    q = _q("prv-p-01")
    hits = retriever_doc01.search(consulta_da_questao(q), 2)
    com, sem = fake_llm_cls(["A"]), fake_llm_cls(["A"])
    responder_letra(q, com, hits)
    responder_letra(q, sem, None)
    assert "Trechos:" in com.chamadas[0][1] and "Trechos:" not in sem.chamadas[0][1]
    assert "Responda só com a letra da alternativa correta." in sem.chamadas[0][1]
    assert "C) três" in sem.chamadas[0][1]


def test_consulta_truncada():
    q = Question("x", "prova", None, None, None, None, "e" * 3000, {"A": "a"}, "A", None, "ok", [])
    assert len(consulta_da_questao(q)) == 2000


def test_recuperacao_conta_doc_no_topk(retriever_doc01, fake_llm_cls):
    # só o DOC 01 está indexado: a questão do DOC 02 nunca é recuperada
    conn = _conn(materiais=[_q("mat-01", "material", 1), _q("mat-02", "material", 2)])
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A"] * 4), "m")
    assert r.recuperacao["material"]["com"] == (1, 2)
    assert r.recuperacao["material"]["sem"] == (1, 2)


def test_geral_fica_fora_da_recuperacao(retriever_doc01, fake_llm_cls):
    provas = [_q("prv-p-01"), _q("prv-p-02"), _q("prv-p-03")]
    conn = _conn(provas=provas, classif={"prv-p-01": 1, "prv-p-02": None})  # 03 não classificada
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A"] * 6), "m")
    assert r.recuperacao["prova"]["com"] == (1, 1)


def test_doc24_separado(retriever_doc01, fake_llm_cls):
    provas = [_q("prv-p-01"), _q("prv-p-02")]
    conn = _conn(provas=provas, classif={"prv-p-01": 1, "prv-p-02": 24})
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A"] * 4), "m")
    assert r.recuperacao["prova"]["com"] == (1, 2)
    assert r.recuperacao["prova"]["sem"] == (1, 1)


def test_acerto_rag_e_semrag_separados(retriever_doc01, fake_llm_cls):
    provas = [_q("prv-p-01", banca="FGV"), _q("prv-p-02", banca="CESPE")]
    conn = _conn(provas=provas, materiais=[_q("mat-01", "material", 1, banca=None)])
    # ordem das chamadas: por questão, primeiro com RAG, depois sem RAG
    llm = fake_llm_cls(["A", "B", "nenhuma", "A", "A", "A"])
    r = avaliar(conn, retriever_doc01, llm, "m")
    assert r.acerto["prova"]["geral"] == {"n": 2, "rag": 1, "semrag": 1}
    assert r.acerto["prova"]["bancas"]["FGV"] == {"n": 1, "rag": 1, "semrag": 0}
    assert r.acerto["prova"]["bancas"]["CESPE"] == {"n": 1, "rag": 0, "semrag": 1}
    assert r.acerto["material"]["geral"] == {"n": 1, "rag": 1, "semrag": 1}
    assert "Trechos:" in llm.chamadas[0][1] and "Trechos:" not in llm.chamadas[1][1]
    assert not r.interrompido


def test_cache_evita_rechamar(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01")])
    r1 = avaliar(conn, retriever_doc01, fake_llm_cls(["A", "nenhuma"]), "m")
    vazia = fake_llm_cls([])
    r2 = avaliar(conn, retriever_doc01, vazia, "m")
    assert vazia.chamadas == []
    assert r2.acerto == r1.acerto
    # outro modelo não reaproveita o cache
    outra = fake_llm_cls(["A", "A"])
    avaliar(conn, retriever_doc01, outra, "outro")
    assert len(outra.chamadas) == 2


class _RetrieverFixo:
    """Devolve sempre os mesmos hits, para controlar o que entra no prompt."""

    def __init__(self, hits):
        self.hits = hits

    def search(self, consulta, k):
        return self.hits


def test_cache_e_chaveado_pelo_prompt(retriever_doc01, fake_llm_cls):
    q = _q("prv-p-01")
    hits = retriever_doc01.search(consulta_da_questao(q), 3)
    assert len({h.chunk.id for h in hits}) >= 2
    conn = _conn(provas=[q])
    primeira = fake_llm_cls(["A", "A"])
    avaliar(conn, _RetrieverFixo(hits[:1]), primeira, "m")
    assert len(primeira.chamadas) == 2
    # mesmo prompt (mesmos hits), mesmo k ou não: nada é perguntado de novo
    mesma = fake_llm_cls([])
    avaliar(conn, _RetrieverFixo(hits[:1]), mesma, "m", k=7)
    assert mesma.chamadas == []
    # outros trechos recuperados: só o modo com RAG é perguntado de novo
    outra = fake_llm_cls(["B"])
    r = avaliar(conn, _RetrieverFixo(hits[1:2]), outra, "m")
    assert len(outra.chamadas) == 1 and "Trechos:" in outra.chamadas[0][1]
    assert r.acerto["prova"]["geral"] == {"n": 1, "rag": 0, "semrag": 1}


def test_cache_guarda_resposta_bruta(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01", gab="B")])
    avaliar(conn, retriever_doc01, fake_llm_cls(["Letra B. Justificativa.", "nenhuma"]), "m")
    assert sorted(x["valor"] for x in conn.execute("SELECT valor FROM lote_cache")) == [
        "Letra B. Justificativa.", "nenhuma"]
    r = avaliar(conn, retriever_doc01, fake_llm_cls([]), "m")
    assert r.acerto["prova"]["geral"] == {"n": 1, "rag": 1, "semrag": 0}


def test_limite_por_conjunto(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01"), _q("prv-p-02")],
                 materiais=[_q("mat-01", "material", 1), _q("mat-02", "material", 1)])
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A"] * 4), "m", limite=1)
    assert r.acerto["prova"]["geral"]["n"] == 1 and r.acerto["material"]["geral"]["n"] == 1
    md = render_markdown(r, "d")
    assert ("Amostra: primeiras 1 questões por conjunto (prova: 1 de 2 disponíveis; "
            "material: 1 de 2 disponíveis).") in md


def test_limite_que_nao_corta_nao_vira_amostra(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01")])
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A"] * 2), "m", limite=5)
    md = render_markdown(r, "d")
    assert "Amostra" not in md and "Questões avaliadas: 1 de 1." in md
    r = avaliar(conn, retriever_doc01, fake_llm_cls([]), "m")
    assert "Amostra" not in render_markdown(r, "d")


def test_aviso_de_fallback_so_com_varios_provedores(retriever_doc01, fake_llm_cls):
    nota = "Com fallback entre provedores, as respostas podem vir de mais de um dos modelos listados."
    r = avaliar(_conn(), retriever_doc01, fake_llm_cls([]), "gemini:x,groq:y")
    assert nota in render_markdown(r, "d")
    r = avaliar(_conn(), retriever_doc01, fake_llm_cls([]), "gemini:x")
    assert nota not in render_markdown(r, "d")


def test_interrupcao_gera_relatorio_parcial(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01"), _q("prv-p-02")])

    class Quebra(fake_llm_cls):
        def complete(self, system, user):
            if len(self.chamadas) == 2:
                self.chamadas.append((system, user))
                raise LLMUnavailable("cota")
            return super().complete(system, user)

    r = avaliar(conn, retriever_doc01, Quebra(["A", "A"]), "m")
    assert r.interrompido and r.motivo.startswith("prv-p-02: ") and "cota" in r.motivo
    assert (r.avaliadas, r.total) == (1, 2)
    md = render_markdown(r, "2026-12-17")
    assert ("Avaliação parcial: 1 de 2 questões avaliadas (lote interrompido: cota do LLM atingida ou "
            "provedor indisponível).") in md
    # retoma sem repetir as respostas já obtidas
    retomada = fake_llm_cls(["A", "A"])
    r2 = avaliar(conn, retriever_doc01, retomada, "m")
    assert not r2.interrompido and (r2.avaliadas, r2.total) == (2, 2)
    assert len(retomada.chamadas) == 2


def test_markdown_tem_aviso_in_sample_e_nao_tem_enunciado(retriever_doc01, fake_llm_cls):
    conn = _conn(provas=[_q("prv-p-01"), _q("prv-p-02")], materiais=[_q("mat-01", "material", 1)],
                 classif={"prv-p-01": 1})
    r = avaliar(conn, retriever_doc01, fake_llm_cls(["A", "A", "B", "B", "A", "A"]), "prov:mod",
                modelo_embeddings="emb-x")
    md = render_markdown(r, "2026-12-17")
    assert ("Avaliação in-sample: o material de estudo foi escrito a partir destas mesmas provas, "
            "então estes números tendem a ser otimistas e não medem generalização para provas novas.") in md
    assert "Enunciado sintético" not in md and "três" not in md
    assert "2026-12-17" in md and "prov:mod" in md and "emb-x" in md
    assert "Erros com RAG" in md and "prv-p-02" in md
    assert render_markdown(r, "2026-12-17") == md


def test_sem_questoes_renderiza(retriever_doc01, fake_llm_cls):
    r = avaliar(_conn(), retriever_doc01, fake_llm_cls([]), "m")
    assert (r.avaliadas, r.total) == (0, 0)
    assert "—" in render_markdown(r, "d")


def test_lote_cache_sobrevive_ao_cache_clear():
    conn = novo_banco()
    db.lote_put(conn, "k", "A")
    db.cache_clear(conn)
    assert db.lote_get(conn, "k") == "A" and db.lote_get(conn, "x") is None
