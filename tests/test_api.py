"""API HTTP de estudo: simulados, respostas, desempenho, revisão e perguntas (só dados sintéticos)."""

import shutil

import pytest
from pydantic import SecretStr
from conftest import FakeEmbedder, FakeLLM, questao
from fastapi.testclient import TestClient

from rag_concursos.api.app import create_app
from rag_concursos.config import Settings
from rag_concursos.estudo import apoio
from rag_concursos.index.hybrid import Hit
from rag_concursos.llm.client import LLMError, LLMUnavailable
from rag_concursos.material.models import Chunk, DocMeta
from rag_concursos.storage import db

ELEGIVEIS = {"prv-p1-1", "prv-p1-2", "prv-p1-3", "mat-01-1"}
CAMPOS_PUBLICOS = {"id", "origem", "status", "banca", "orgao", "ano", "doc_id", "tema",
                   "enunciado", "alternativas"}


def _ingerir_doc01(settings: Settings, docs_dir, tmp_path) -> None:
    from rag_concursos.ingest import ingest_documents

    d = tmp_path / "docs01"
    d.mkdir(exist_ok=True)
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    conn = db.conectar(settings.url_do_banco)
    ingest_documents(d, conn, FakeEmbedder())
    conn.close()


def _cliente(settings: Settings, llm=None) -> TestClient:
    llm = llm if llm is not None else FakeLLM([])
    app = create_app(settings, embedder_factory=lambda s: FakeEmbedder(), llm_factory=lambda s: llm)
    return TestClient(app)


@pytest.fixture
def cliente(settings) -> TestClient:
    return _cliente(settings)


@pytest.fixture
def cliente_com_indice(settings, docs_dir, tmp_path) -> TestClient:
    _ingerir_doc01(settings, docs_dir, tmp_path)
    return _cliente(settings)


def _criar(cliente, **corpo) -> dict:
    r = cliente.post("/api/simulados", json=corpo)
    assert r.status_code == 201, r.text
    return r.json()


def _responder(cliente, questao_id, alternativa, simulado_id=None):
    corpo = {"questao_id": questao_id, "alternativa": alternativa}
    if simulado_id is not None:
        corpo["simulado_id"] = simulado_id
    return cliente.post("/api/respostas", json=corpo)


def test_filtros_lista_temas_bancas_e_conta_so_elegiveis(cliente):
    r = cliente.get("/api/filtros")
    assert r.status_code == 200
    assert r.json() == {
        "temas": [
            {"doc_id": 1, "tema": "Banco de dados", "prioridade": "A", "questoes": 2},
            {"doc_id": 2, "tema": "Redes", "prioridade": "M", "questoes": 1},
            {"doc_id": 3, "tema": "Segurança", "prioridade": "B", "questoes": 0},
        ],
        "bancas": ["CESPE", "FGV"],
        "origens": ["material", "prova"],
        "sem_tema": 1,
    }


def test_criar_simulado_nao_expoe_gabarito_nem_comentario(cliente):
    r = cliente.post("/api/simulados", json={"quantidade": 2})
    assert r.status_code == 201
    corpo = r.json()
    assert len(corpo["questoes"]) == 2
    assert all("gabarito" not in q and "comentario" not in q and q["resposta"] is None
               for q in corpo["questoes"])
    assert all(set(q) == CAMPOS_PUBLICOS | {"ordem", "resposta"} for q in corpo["questoes"])
    assert [q["ordem"] for q in corpo["questoes"]] == [1, 2]
    assert corpo["filtros"]["quantidade"] == 2 and corpo["indisponiveis"] == []
    assert isinstance(corpo["id"], int) and corpo["criado_em"]


def test_simulado_nunca_traz_anulada_nem_incompleta(cliente):
    corpo = _criar(cliente, quantidade=100)
    assert {q["id"] for q in corpo["questoes"]} == ELEGIVEIS
    por_id = {q["id"]: q for q in corpo["questoes"]}
    assert por_id["prv-p1-2"]["status"] == "preliminar"
    assert por_id["mat-01-1"]["origem"] == "material"
    assert por_id["prv-p1-3"]["tema"] == "Geral"
    assert por_id["prv-p1-1"]["tema"] == "Banco de dados"


def test_filtros_devolve_prioridade_como_letra(settings):
    conn = db.conectar(settings.url_do_banco)
    db.replace_document(conn, DocMeta(4, "Discursiva", "A (se houver discursiva)", None, "DOC 04.pdf"),
                        "h4", [], [])
    conn.close()
    temas = {t["doc_id"]: t for t in _cliente(settings).get("/api/filtros").json()["temas"]}
    assert temas[4]["prioridade"] == "A"
    assert [temas[d]["prioridade"] for d in (1, 2, 3)] == ["A", "M", "B"]


def test_erro_de_validacao_devolve_detail_em_texto(cliente):
    r = cliente.post("/api/simulados", json={"quantidade": 0})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str) and detail.startswith("quantidade: ")

    r = cliente.post("/api/respostas", json={"alternativa": "A"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str) and detail.startswith("questao_id: ")


def test_simulado_menor_que_o_pedido_informa_solicitadas(cliente):
    corpo = _criar(cliente, origens=["prova"], quantidade=10)
    assert corpo["solicitadas"] == 10
    assert len(corpo["questoes"]) == 3


def test_filtros_sem_questao_devolve_422(cliente):
    r = cliente.post("/api/simulados", json={"bancas": ["BANCA INEXISTENTE"]})
    assert r.status_code == 422
    assert "Nenhuma questão" in r.json()["detail"]


def test_quantidade_invalida_devolve_422(cliente):
    for quantidade in (0, 101, -3):
        r = cliente.post("/api/simulados", json={"quantidade": quantidade})
        assert r.status_code == 422
        assert r.json()["detail"]


def test_responder_devolve_gabarito_comentario_e_status(cliente):
    r = _responder(cliente, "prv-p1-2", "b")
    assert r.status_code == 200
    assert r.json() == {
        "questao_id": "prv-p1-2", "alternativa": "B", "correta": True, "gabarito": "B",
        "comentario": "Comentário da preliminar", "status": "preliminar", "em_revisao": False,
        "acertos_seguidos": 0, "trechos": [],
    }


def test_responder_letra_invalida_devolve_422_e_nao_grava(cliente):
    r = _responder(cliente, "prv-p1-1", "Z")
    assert r.status_code == 422
    assert "inválida" in r.json()["detail"]
    assert cliente.get("/api/desempenho").json()["respondidas"] == 0


def test_responder_questao_anulada_devolve_422(cliente):
    assert _responder(cliente, "prv-p1-4", "A").status_code == 422


def test_responder_duas_vezes_no_simulado_devolve_409(cliente):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    qid = sim["questoes"][0]["id"]
    assert _responder(cliente, qid, "A", sim["id"]).status_code == 200
    r = _responder(cliente, qid, "B", sim["id"])
    assert r.status_code == 409
    assert r.json()["detail"]
    assert cliente.get("/api/desempenho").json()["respondidas"] == 1


def test_responder_questao_inexistente_devolve_404(cliente):
    assert _responder(cliente, "nao-existe", "A").status_code == 404


def test_responder_em_simulado_inexistente_devolve_404(cliente):
    r = _responder(cliente, "prv-p1-1", "A", simulado_id=999)
    assert r.status_code == 404
    assert cliente.get("/api/desempenho").json()["respondidas"] == 0


def test_responder_questao_fora_do_simulado_devolve_422(cliente):
    sim = _criar(cliente, doc_ids=[2], quantidade=1)
    assert _responder(cliente, "prv-p1-1", "A", sim["id"]).status_code == 422


def test_get_simulado_mostra_resposta_so_das_respondidas(cliente):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    respondida = sim["questoes"][1]["id"]
    _responder(cliente, respondida, "E", sim["id"])
    _responder(cliente, sim["questoes"][2]["id"], "A")  # fora do simulado: não aparece

    r = cliente.get(f"/api/simulados/{sim['id']}")
    assert r.status_code == 200
    corpo = r.json()
    assert [q["id"] for q in corpo["questoes"]] == [q["id"] for q in sim["questoes"]]
    for q in corpo["questoes"]:
        assert "gabarito" not in q and "comentario" not in q
        if q["id"] == respondida:
            assert q["resposta"]["alternativa"] == "E"
            assert q["resposta"]["correta"] is False
            assert q["resposta"]["gabarito"] in "AB"
            assert q["resposta"]["em_revisao"] is True
            assert q["resposta"]["trechos"] == []
        else:
            assert q["resposta"] is None
    assert corpo["solicitadas"] == 3


def test_get_simulado_inexistente_devolve_404(cliente):
    assert cliente.get("/api/simulados/999").status_code == 404


def test_get_simulado_com_questao_removida_do_banco(cliente, settings):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    with db.conectar(settings.url_do_banco) as conn:
        conn.execute("DELETE FROM questoes WHERE id = 'prv-p1-3'")

    r = cliente.get(f"/api/simulados/{sim['id']}")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["indisponiveis"] == ["prv-p1-3"]
    assert {q["id"] for q in corpo["questoes"]} == {"prv-p1-1", "prv-p1-2"}


def _mudar_status(settings: Settings, questao_id: str, status: str) -> None:
    with db.conectar(settings.url_do_banco) as conn:
        conn.execute("UPDATE questoes SET status = %s, gabarito = NULL WHERE id = %s", (status, questao_id))


def test_get_simulado_com_questao_respondida_que_virou_incompleta(cliente, settings):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    qid = sim["questoes"][0]["id"]
    antes = _responder(cliente, qid, "A", sim["id"]).json()
    _mudar_status(settings, qid, "incompleta")

    r = cliente.get(f"/api/simulados/{sim['id']}")
    assert r.status_code == 200
    q = next(x for x in r.json()["questoes"] if x["id"] == qid)
    assert q["status"] == "incompleta"
    assert q["resposta"]["gabarito"] is None
    assert q["resposta"]["alternativa"] == "A"
    assert q["resposta"]["correta"] is antes["correta"]


def test_get_simulado_recalcula_correta_quando_gabarito_muda(cliente, settings):
    sim = _criar(cliente, origens=["prova"], doc_ids=[1], quantidade=1)
    assert [q["id"] for q in sim["questoes"]] == ["prv-p1-1"]  # gabarito "A"
    assert _responder(cliente, "prv-p1-1", "B", sim["id"]).json()["correta"] is False
    with db.conectar(settings.url_do_banco) as conn:
        conn.execute("UPDATE questoes SET gabarito = 'B' WHERE id = 'prv-p1-1'")

    resposta = cliente.get(f"/api/simulados/{sim['id']}").json()["questoes"][0]["resposta"]
    assert (resposta["alternativa"], resposta["gabarito"], resposta["correta"]) == ("B", "B", True)
    assert cliente.get("/api/desempenho").json()["acertos"] == 1


def test_questao_do_simulado_que_virou_anulada_nao_pode_ser_respondida(cliente, settings):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    qid = sim["questoes"][0]["id"]
    _mudar_status(settings, qid, "anulada")

    r = cliente.get(f"/api/simulados/{sim['id']}")
    assert r.status_code == 200
    q = next(x for x in r.json()["questoes"] if x["id"] == qid)
    assert q["status"] == "anulada" and q["resposta"] is None

    assert _responder(cliente, qid, "A", sim["id"]).status_code == 422
    assert cliente.get("/api/desempenho").json()["respondidas"] == 0


def test_revisao_lista_erradas_e_some_apos_dois_acertos(cliente):
    assert cliente.get("/api/revisao").json() == {"questoes": []}
    assert _responder(cliente, "prv-p1-1", "B").json()["em_revisao"] is True

    questoes = cliente.get("/api/revisao").json()["questoes"]
    assert [q["id"] for q in questoes] == ["prv-p1-1"]
    assert questoes[0]["acertos_seguidos"] == 0 and questoes[0]["ultima_tentativa"]
    assert set(questoes[0]) == CAMPOS_PUBLICOS | {"acertos_seguidos", "ultima_tentativa"}

    _responder(cliente, "prv-p1-1", "A")
    assert cliente.get("/api/revisao").json()["questoes"][0]["acertos_seguidos"] == 1
    segundo = _responder(cliente, "prv-p1-1", "A").json()
    assert segundo["em_revisao"] is False and segundo["acertos_seguidos"] == 2
    assert cliente.get("/api/revisao").json() == {"questoes": []}


def test_simulado_somente_revisao(cliente):
    r = cliente.post("/api/simulados", json={"somente_revisao": True})
    assert r.status_code == 422  # revisão vazia

    _responder(cliente, "prv-p1-2", "A")
    corpo = _criar(cliente, somente_revisao=True, quantidade=5)
    assert [q["id"] for q in corpo["questoes"]] == ["prv-p1-2"]
    assert corpo["filtros"]["somente_revisao"] is True


def test_desempenho_apos_respostas(cliente):
    sim = _criar(cliente, origens=["prova"], quantidade=3)
    _responder(cliente, "prv-p1-1", "A", sim["id"])
    _responder(cliente, "prv-p1-2", "A", sim["id"])

    r = cliente.get("/api/desempenho")
    assert r.status_code == 200
    d = r.json()
    assert d["respondidas"] == 2 and d["acertos"] == 1
    assert d["por_tema"] == [
        {"doc_id": 1, "tema": "Banco de dados", "prioridade": "A", "respondidas": 1, "acertos": 1,
         "taxa": 1.0},
        {"doc_id": 2, "tema": "Redes", "prioridade": "M", "respondidas": 1, "acertos": 0, "taxa": 0.0},
    ]
    assert d["por_banca"] == [
        {"banca": "CESPE", "respondidas": 1, "acertos": 0, "taxa": 0.0},
        {"banca": "FGV", "respondidas": 1, "acertos": 1, "taxa": 1.0},
    ]
    assert d["historico"] == [{"id": sim["id"], "criado_em": sim["criado_em"], "total": 3,
                               "respondidas": 2, "acertos": 1, "taxa": 0.5}]
    assert d["foco"] == []
    assert d["nao_praticados"] == [
        {"doc_id": 1, "tema": "Banco de dados", "prioridade": "A", "respondidas": 1, "acertos": 1,
         "taxa": 1.0},
    ]


def test_estudo_funciona_sem_indice(cliente):
    r = _responder(cliente, "prv-p1-1", "A")
    assert r.status_code == 200
    assert r.json()["trechos"] == []


def test_trechos_de_apoio_com_indice(cliente_com_indice):
    r = _responder(cliente_com_indice, "prv-p1-1", "A")
    assert r.status_code == 200
    trechos = r.json()["trechos"]
    assert 0 < len(trechos) <= 2
    assert all(t["fonte"].startswith("DOC 01") and t["texto"] for t in trechos)


class _RetrieverFalho:
    def search(self, pergunta, k=5, doc_ids=None, secoes=None):
        raise OSError("índice corrompido")


def test_resposta_e_devolvida_mesmo_se_a_busca_de_trechos_falhar(cliente, caplog):
    cliente.app.state.recursos._retriever = _RetrieverFalho()
    r = _responder(cliente, "prv-p1-1", "B")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["trechos"] == []
    assert corpo["gabarito"] == "A" and corpo["correta"] is False and corpo["em_revisao"] is True
    assert cliente.get("/api/desempenho").json()["respondidas"] == 1
    assert "OSError" in caplog.text and "índice corrompido" in caplog.text


def test_indice_criado_depois_passa_a_ser_usado(settings, docs_dir, tmp_path):
    cliente = _cliente(settings)
    assert _responder(cliente, "prv-p1-1", "A").json()["trechos"] == []
    _ingerir_doc01(settings, docs_dir, tmp_path)
    assert _responder(cliente, "prv-p1-1", "A").json()["trechos"] != []


class _RetrieverEspiao:
    def __init__(self):
        self.chamadas = []

    def search(self, pergunta, k=5, doc_ids=None, secoes=None):
        self.chamadas.append((pergunta, k, doc_ids))
        chunk = Chunk("c1", doc_ids[0], "Tema", "A", "Teoria essencial", 3, 3, "texto")
        return [Hit(chunk, 1.0)]


def test_doc_24_e_sem_tema_nao_trazem_trechos():
    espiao = _RetrieverEspiao()
    assert apoio.DOC_SEM_TRECHO == 24
    assert apoio.trechos_de_apoio(questao("a", doc_id=24), espiao) == []
    assert apoio.trechos_de_apoio(questao("b", doc_id=None), espiao) == []
    assert apoio.trechos_de_apoio(questao("c", doc_id=5), None) == []
    assert espiao.chamadas == []

    hits = apoio.trechos_de_apoio(questao("d", doc_id=5), espiao)
    assert len(hits) == 1
    _, k, doc_ids = espiao.chamadas[0]
    assert k == 2 and doc_ids == [5]


def test_perguntar_devolve_texto_e_citacoes(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    llm = FakeLLM(["Resposta [1]."])
    r = _cliente(settings, llm).post("/api/perguntar", json={"pergunta": "O que é uma chave primária?"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["texto"] == "Resposta [1]."
    assert corpo["recusou"] is False and corpo["sem_citacao"] is False
    assert len(corpo["citacoes"]) == 1
    c = corpo["citacoes"][0]
    assert c["n"] == 1 and c["doc_id"] == 1 and c["fonte"].startswith("DOC 01") and c["tema"]
    assert len(llm.chamadas) == 1


def test_perguntar_sem_llm_devolve_503(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente(settings, FakeLLM(LLMUnavailable("cota"))).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"})
    assert r.status_code == 503
    assert "cota" in r.json()["detail"]


def test_perguntar_erro_do_provedor_devolve_502(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente(settings, FakeLLM(LLMError("groq: falhou"))).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"})
    assert r.status_code == 502
    assert "falhou" in r.json()["detail"]


def test_perguntar_sem_indice_devolve_503(settings):
    llm = FakeLLM(["nunca usado"])
    r = _cliente(settings, llm).post("/api/perguntar", json={"pergunta": "O que é SQL?"})
    assert r.status_code == 503
    assert "Índice" in r.json()["detail"]
    assert llm.chamadas == []


def test_aquecer_carrega_embedder_sem_requisicao(settings):
    import threading

    carregou = threading.Event()

    def fabrica(_s):
        carregou.set()
        return FakeEmbedder()

    create_app(settings, embedder_factory=fabrica, llm_factory=lambda s: FakeLLM([]), aquecer=True)
    assert carregou.wait(timeout=5)


def test_aquecer_ja_carrega_o_modelo_de_embeddings(settings):
    import threading

    carregou_modelo = threading.Event()

    class EmbedderQueAvisa(FakeEmbedder):
        def embed_query(self, text):
            carregou_modelo.set()
            return super().embed_query(text)

    create_app(settings, embedder_factory=lambda _s: EmbedderQueAvisa(), llm_factory=lambda s: FakeLLM([]),
               aquecer=True)
    assert carregou_modelo.wait(timeout=5)


def test_sem_aquecer_embedder_fica_sob_demanda(settings):
    chamadas = []
    create_app(settings, embedder_factory=lambda s: chamadas.append(s) or FakeEmbedder(),
               llm_factory=lambda s: FakeLLM([]))
    assert chamadas == []


# --- Modo público: chave de cada visitante, sem histórico ---

CHAVE = "gsk_segredo_do_visitante_123"


def _cliente_publico(settings, llm_por_chave=None, llm_do_site=None, **extra) -> TestClient:
    # Sem chave do site por padrão (o .env de quem roda os testes pode ter uma).
    s = settings.model_copy(update={"modo_publico": True, "groq_api_key": None, "gemini_api_key": None, **extra})
    app = create_app(s, embedder_factory=lambda _s: FakeEmbedder(),
                     llm_factory=lambda _s: llm_do_site or FakeLLM(["nunca: a chave do servidor não é usada"]),
                     llm_por_chave=llm_por_chave or (lambda p, c, m: FakeLLM(["Resposta [1]."])))
    return TestClient(app)


def _cabecalhos(chave=CHAVE, provedor="groq", modelo="modelo-x") -> dict:
    h = {}
    if chave:
        h |= {"X-LLM-Provedor": provedor, "X-LLM-Chave": chave, "X-LLM-Modelo": modelo}
    return h


def test_config_informa_o_modo_e_os_provedores(settings):
    corpo = _cliente(settings).get("/api/config").json()
    assert corpo["modo_publico"] is False
    nomes = {p["nome"]: p["modelo_padrao"] for p in corpo["provedores"]}
    assert nomes["groq"] == "openai/gpt-oss-120b" and "gemini" in nomes
    assert _cliente_publico(settings).get("/api/config").json()["modo_publico"] is True


def test_publico_usa_a_chave_do_visitante(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    recebidos = []

    def fabrica(provedor, chave, modelo):
        recebidos.append((provedor, chave, modelo))
        return FakeLLM(["Resposta [1]."])

    r = _cliente_publico(settings, fabrica).post("/api/perguntar", json={"pergunta": "O que é SQL?"},
                                                headers=_cabecalhos())
    assert r.status_code == 200, r.text
    assert recebidos == [("groq", CHAVE, "modelo-x")]


def test_publico_sem_chave_pede_configuracao(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente_publico(settings).post("/api/perguntar", json={"pergunta": "O que é SQL?"},
                                        headers=_cabecalhos(chave=None))
    assert r.status_code == 401
    assert "Configurações" in r.json()["detail"]


_SITE = {"groq_api_key": "gsk_DONO_DO_SITE", "groq_model": "modelo-do-site"}


def test_config_informa_se_o_site_tem_chave(settings):
    assert _cliente_publico(settings, **_SITE).get("/api/config").json()["chave_do_site"] is True
    assert _cliente_publico(settings).get("/api/config").json()["chave_do_site"] is False
    local = settings.model_copy(update=_SITE)
    assert _cliente(local, FakeLLM([])).get("/api/config").json()["chave_do_site"] is False


FORMULARIO = "https://forms.gle/x6ZGam3rnUa81F3C9"


def test_config_traz_o_link_do_formulario_de_contribuicao(settings):
    assert _cliente(settings).get("/api/config").json()["formulario_contribuicao"] == FORMULARIO
    outro = settings.model_copy(update={"contribuicoes_formulario_url": "https://forms.gle/outro"})
    assert _cliente(outro).get("/api/config").json()["formulario_contribuicao"] == "https://forms.gle/outro"
    sem = settings.model_copy(update={"contribuicoes_formulario_url": None})
    assert _cliente(sem).get("/api/config").json()["formulario_contribuicao"] is None


@pytest.mark.parametrize("url", ["javascript:alert(1)", "http://forms.gle/x", "forms.gle/x", ""])
def test_link_do_formulario_so_vale_com_https(settings, url):
    s = settings.model_copy(update={"contribuicoes_formulario_url": url})
    assert _cliente(s).get("/api/config").json()["formulario_contribuicao"] is None


def test_publico_sem_chave_usa_a_chave_do_site(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    do_visitante = []
    site = FakeLLM(["Resposta do site [1]."])
    r = _cliente_publico(settings, lambda p, c, m: do_visitante.append(c) or FakeLLM(["x"]), llm_do_site=site,
                         **_SITE).post("/api/perguntar", json={"pergunta": "O que é SQL?"},
                                       headers=_cabecalhos(chave=None))
    assert r.status_code == 200, r.text
    assert r.json()["texto"].startswith("Resposta do site")
    assert len(site.chamadas) == 1 and do_visitante == []


def test_publico_com_chave_do_visitante_nao_gasta_a_do_site(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    site = FakeLLM(["nunca"])
    r = _cliente_publico(settings, llm_do_site=site, **_SITE).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos())
    assert r.status_code == 200, r.text
    assert site.chamadas == []


@pytest.mark.parametrize("erro", [LLMError("groq: RateLimitError: cota de gsk_DONO_DO_SITE"),
                                  LLMUnavailable("Nenhum provedor de LLM respondeu: groq: 429 gsk_DONO_DO_SITE")])
def test_cota_do_site_acabou_pede_a_chave_pessoal(settings, docs_dir, tmp_path, erro):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente_publico(settings, llm_do_site=FakeLLM(erro), **_SITE).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos(chave=None))
    assert r.status_code == 503
    detalhe = r.json()["detail"]
    assert "chave de API pessoal" in detalhe and "Configurações" in detalhe
    assert "gsk_DONO_DO_SITE" not in r.text


def test_chave_do_site_tem_teto_global_que_ip_trocado_nao_fura(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    cliente = _cliente_publico(settings, llm_do_site=FakeLLM(["Resposta [1]."] * 5),
                               limite_chave_do_site_por_hora=2, **_SITE)
    pergunta = {"pergunta": "O que é SQL?"}
    for n in (1, 2):
        r = cliente.post("/api/perguntar", json=pergunta, headers={"X-Forwarded-For": f"10.0.0.{n}"})
        assert r.status_code == 200, r.text
    r = cliente.post("/api/perguntar", json=pergunta, headers={"X-Forwarded-For": "10.0.0.3"})
    assert r.status_code == 503
    assert "chave de API pessoal" in r.json()["detail"]
    # Quem traz a própria chave não entra no teto da chave do site.
    r = cliente.post("/api/perguntar", json=pergunta, headers=_cabecalhos() | {"X-Forwarded-For": "10.0.0.4"})
    assert r.status_code == 200, r.text


def test_com_segredo_de_origem_so_atende_quem_vem_pelo_worker(settings):
    cliente = _cliente_publico(settings, segredo_origem=SecretStr("s3gr3d0-do-worker"))
    for cabecalhos in ({}, {"X-Segredo-Origem": "errado"}):
        r = cliente.get("/api/config", headers=cabecalhos)
        assert r.status_code == 403
        assert "s3gr3d0" not in r.text
    assert cliente.get("/", headers={}).status_code == 403
    r = cliente.get("/api/config", headers={"X-Segredo-Origem": "s3gr3d0-do-worker"})
    assert r.status_code == 200, r.text


def test_segredo_de_origem_nao_vale_no_uso_local(settings):
    local = settings.model_copy(update={"segredo_origem": SecretStr("s3gr3d0")})
    assert _cliente(local).get("/api/config").status_code == 200


def test_modelo_vazio_usa_o_padrao_do_provedor(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    recebidos = []
    cliente = _cliente_publico(settings, lambda p, c, m: recebidos.append(m) or FakeLLM(["Resposta [1]."]))
    cliente.post("/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos(modelo=""))
    assert recebidos == ["openai/gpt-oss-120b"]


def test_provedor_desconhecido_devolve_422(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente_publico(settings).post("/api/perguntar", json={"pergunta": "O que é SQL?"},
                                        headers=_cabecalhos(provedor="outro"))
    assert r.status_code == 422


def test_erro_do_provedor_nao_devolve_a_chave(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    erro = LLMError(f"groq: AuthenticationError: Invalid API Key {CHAVE}")
    r = _cliente_publico(settings, lambda p, c, m: FakeLLM(erro)).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos())
    assert r.status_code == 502
    assert CHAVE not in r.text and "recusou a sua chave" in r.json()["detail"]


def test_outro_erro_do_provedor_tambem_esconde_a_chave(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    erro = LLMError(f"groq: RateLimitError: limite para {CHAVE}")
    r = _cliente_publico(settings, lambda p, c, m: FakeLLM(erro)).post(
        "/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos())
    assert r.status_code == 502
    assert CHAVE not in r.text and "***" in r.json()["detail"]


def test_modo_local_aceita_chave_do_navegador(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    recebidos = []
    app = create_app(settings, embedder_factory=lambda _s: FakeEmbedder(),
                     llm_factory=lambda _s: FakeLLM(["do servidor"]),
                     llm_por_chave=lambda p, c, m: recebidos.append(c) or FakeLLM(["Resposta [1]."]))
    r = TestClient(app).post("/api/perguntar", json={"pergunta": "O que é SQL?"}, headers=_cabecalhos())
    assert r.status_code == 200 and recebidos == [CHAVE]


def test_limite_de_perguntas_por_minuto(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    cliente = _cliente_publico(settings, lambda p, c, m: FakeLLM(["Resposta [1]."] * 5),
                               limite_perguntas_por_minuto=2)
    codigos = [cliente.post("/api/perguntar", json={"pergunta": f"O que é SQL {i}?"},
                            headers=_cabecalhos()).status_code for i in range(3)]
    assert codigos == [200, 200, 429]


# --- Segurança do modo público ---

def test_publico_nao_grava_historico(settings):
    cliente = _cliente_publico(settings)
    sim = cliente.post("/api/simulados", json={"quantidade": 2})
    assert sim.status_code == 201, sim.text
    q = sim.json()["questoes"][0]
    r = cliente.post("/api/respostas", json={"questao_id": q["id"], "alternativa": "B",
                                             "simulado_id": sim.json()["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["gabarito"] and r.json()["em_revisao"] is False
    # respondida de novo: sem histórico, não há "já respondida"
    assert cliente.post("/api/respostas", json={"questao_id": q["id"], "alternativa": "B"}).status_code == 200
    with db.conectar(settings.url_do_banco) as conn:
        for tabela in ("simulados", "respostas", "revisao"):
            assert conn.execute(f"SELECT count(*) AS n FROM estudo.{tabela}").fetchone()["n"] == 0


@pytest.mark.parametrize("rota", ["/api/desempenho", "/api/revisao", "/api/simulados/1"])
def test_publico_sem_rotas_de_historico(settings, rota):
    assert _cliente_publico(settings).get(rota).status_code == 404


def test_publico_recusa_simulado_so_de_revisao(settings):
    r = _cliente_publico(settings).post("/api/simulados", json={"quantidade": 2, "somente_revisao": True})
    assert r.status_code == 422


def test_escritas_tem_limite_por_ip(settings):
    cliente = _cliente_publico(settings, limite_escritas_por_minuto=2)
    codigos = [cliente.post("/api/simulados", json={"quantidade": 1}).status_code for _ in range(3)]
    assert codigos == [201, 201, 429]


def test_ip_vem_do_proxy_confiavel_e_nao_do_que_o_cliente_forjou(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    cliente = _cliente_publico(settings, lambda p, c, m: FakeLLM(["Resposta [1]."] * 9),
                               limite_perguntas_por_minuto=1)
    def perguntar(xff):
        return cliente.post("/api/perguntar", json={"pergunta": f"O que é SQL {xff}?"},
                            headers=_cabecalhos() | {"X-Forwarded-For": xff}).status_code
    # o cliente troca o valor da esquerda a cada pedido; o proxy acrescenta o IP real à direita
    assert perguntar("1.1.1.1, 200.0.0.9") == 200
    assert perguntar("2.2.2.2, 200.0.0.9") == 429
    assert perguntar("3.3.3.3, 200.0.0.10") == 200


# --- Contribuições de visitantes ---

def _cliente_contrib(settings, publicar=None, **extra) -> TestClient:
    s = settings.model_copy(update={"contribuicoes_repo": "dono/contrib", "contribuicoes_token": "tok_SEGREDO",
                                    **extra})
    app = create_app(s, embedder_factory=lambda _s: FakeEmbedder(), llm_factory=lambda _s: FakeLLM([]),
                     publicar_contribuicao=publicar or (lambda envio: 1))
    return TestClient(app)


ANOTACAO = {"titulo": "GitOps", "autor_ou_fonte": "Fulana", "declaracao_direitos": "true", "texto": "Texto bom."}


def test_contribuicoes_desligadas_sem_configuracao(settings):
    cliente = _cliente(settings)
    assert cliente.get("/api/config").json()["aceita_contribuicoes"] is False
    assert cliente.post("/api/contribuicoes", data=ANOTACAO).status_code == 404


def test_envia_anotacao(settings):
    recebidos = []
    cliente = _cliente_contrib(settings, lambda e: recebidos.append(e) or 5)
    assert cliente.get("/api/config").json()["aceita_contribuicoes"] is True
    r = cliente.post("/api/contribuicoes", data=ANOTACAO | {"enviado_por": "Ana"},
                     headers={"X-Forwarded-For": "9.9.9.9"})
    assert r.status_code == 201 and r.json() == {"recebido": True}
    e = recebidos[0]
    assert (e.titulo, e.autor_ou_fonte, e.enviado_por, e.tipo) == ("GitOps", "Fulana", "Ana", "anotacao")
    assert "9.9.9.9" not in repr(e)


def test_envia_arquivo(settings):
    recebidos = []
    cliente = _cliente_contrib(settings, lambda e: recebidos.append(e) or 5)
    dados = {k: v for k, v in ANOTACAO.items() if k != "texto"}
    r = cliente.post("/api/contribuicoes", data=dados, files={"arquivo": ("notas.md", b"# Notas\n\nok", "text/markdown")})
    assert r.status_code == 201, r.text
    assert recebidos[0].nome_conteudo == "conteudo.md"


def test_arquivo_grande_devolve_422(settings):
    from rag_concursos.contribuicoes.envio import LIMITE_ARQUIVO

    dados = {k: v for k, v in ANOTACAO.items() if k != "texto"}
    r = _cliente_contrib(settings).post("/api/contribuicoes", data=dados,
                                        files={"arquivo": ("a.txt", b"x" * (LIMITE_ARQUIVO + 1), "text/plain")})
    assert r.status_code == 422 and "4 MB" in r.json()["detail"]


def test_quarto_envio_na_hora_devolve_429(settings):
    cliente = _cliente_contrib(settings)
    codigos = [cliente.post("/api/contribuicoes", data=ANOTACAO).status_code for _ in range(4)]
    assert codigos == [201, 201, 201, 429]


def test_falha_do_github_devolve_502_sem_token(settings):
    from rag_concursos.contribuicoes.github import FalhaGitHub

    def falhar(_e):
        raise FalhaGitHub("GitHub respondeu 401 em criar a branch tok_SEGREDO")

    r = _cliente_contrib(settings, falhar).post("/api/contribuicoes", data=ANOTACAO)
    assert r.status_code == 502 and "tok_SEGREDO" not in r.text
    assert r.json()["detail"] == "Não foi possível registrar o envio agora. Tente de novo mais tarde."


def test_corpo_grande_e_recusado_antes_de_ler(settings):
    from rag_concursos.contribuicoes.envio import LIMITE_ARQUIVO

    recebidos = []
    cliente = _cliente_contrib(settings, lambda e: recebidos.append(e) or 1)
    dados = {k: v for k, v in ANOTACAO.items() if k != "texto"}
    r = cliente.post("/api/contribuicoes", data=dados,
                     files={"arquivo": ("a.txt", b"x" * (LIMITE_ARQUIVO + 2 * 1024 * 1024), "text/plain")})
    assert r.status_code == 413 and "4 MB" in r.json()["detail"] and not recebidos


def test_corpo_grande_sem_content_length_tambem_e_recusado(settings):
    def pedacos():
        for _ in range(12):
            yield b"x" * (1024 * 1024)

    r = _cliente_contrib(settings).post("/api/contribuicoes", content=pedacos(),
                                        headers={"Content-Type": "multipart/form-data; boundary=abc"})
    assert r.status_code == 413


def test_limite_e_desligado_vem_antes_de_ler_o_corpo(settings):
    cliente = _cliente_contrib(settings)
    for _ in range(3):
        cliente.post("/api/contribuicoes", data=ANOTACAO)
    grande = {"arquivo": ("a.txt", b"x" * (11 * 1024 * 1024), "text/plain")}
    assert cliente.post("/api/contribuicoes", data=ANOTACAO, files=grande).status_code == 429
    assert _cliente(settings).post("/api/contribuicoes", files=grande).status_code == 404


def test_envios_simultaneos_tem_teto(settings, monkeypatch):
    import threading

    from rag_concursos.api import app as modulo

    monkeypatch.setattr(modulo, "ENVIOS_SIMULTANEOS", 1)
    liberar, comecou = threading.Event(), threading.Event()

    def lento(_e):
        comecou.set()
        liberar.wait(5)
        return 1

    cliente = _cliente_contrib(settings, lento)
    codigos = []
    t = threading.Thread(target=lambda: codigos.append(cliente.post("/api/contribuicoes", data=ANOTACAO,
                                                                    headers={"X-Forwarded-For": "1.1.1.1"}).status_code))
    t.start()
    assert comecou.wait(5)
    r = cliente.post("/api/contribuicoes", data=ANOTACAO, headers={"X-Forwarded-For": "2.2.2.2"})
    liberar.set()
    t.join(5)
    assert r.status_code == 503 and codigos == [201]


def test_teto_global_de_envios_por_hora(settings, monkeypatch):
    from rag_concursos.api import app as modulo

    monkeypatch.setattr(modulo, "ENVIOS_POR_HORA_NO_TOTAL", 2)
    s = settings.model_copy(update={"modo_publico": True, "proxies_confiaveis": 1})
    cliente = _cliente_contrib(s)
    codigos = [cliente.post("/api/contribuicoes", data=ANOTACAO, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code
               for i in range(3)]
    assert codigos == [201, 201, 429]


# --- Postgres: pool e site público sem escrita ---

def _contar(settings, *tabelas) -> dict[str, int]:
    with db.conectar(settings.url_do_banco) as conn:
        return {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in tabelas}


TABELAS_ESCRITAS = ("estudo.simulados", "estudo.respostas", "estudo.revisao", "material.cache_respostas")


def _fluxo_publico(cliente) -> None:
    sim = cliente.post("/api/simulados", json={"origens": ["prova"], "quantidade": 2})
    assert sim.status_code == 201, sim.text
    q = sim.json()["questoes"][0]["id"]
    assert cliente.post("/api/respostas", json={"questao_id": q, "alternativa": "B"}).status_code == 200
    r = cliente.post("/api/perguntar", json={"pergunta": "union all"}, headers=_cabecalhos())
    assert r.status_code == 200, r.text


def test_publico_nao_grava_nada_no_banco(settings, docs_dir, tmp_path):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    _fluxo_publico(_cliente_publico(settings))
    assert set(_contar(settings, *TABELAS_ESCRITAS).values()) == {0}


def test_publico_funciona_com_papel_somente_leitura(settings, docs_dir, tmp_path, monkeypatch):
    import psycopg
    from typer.testing import CliRunner

    from rag_concursos import cli

    _ingerir_doc01(settings, docs_dir, tmp_path)
    monkeypatch.setenv("DATABASE_URL", settings.url_do_banco)
    monkeypatch.setenv("SENHA_PUBLICA", "senha-publica-1")
    r = CliRunner().invoke(cli.app, ["criar-papel-publico", "--senha-env", "SENHA_PUBLICA"])
    assert r.exit_code == 0, r.output
    assert "senha-publica-1" not in r.output
    url = psycopg.conninfo.make_conninfo(settings.url_do_banco, user="rag_publico", password="senha-publica-1")
    from pydantic import SecretStr

    publico = settings.model_copy(update={"database_url": SecretStr(url)})
    _fluxo_publico(_cliente_publico(publico))
    with psycopg.connect(url) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("INSERT INTO material.cache_respostas (chave, valor) VALUES ('k', 'v')")
    assert set(_contar(settings, *TABELAS_ESCRITAS).values()) == {0}


def test_pool_reconecta_depois_de_queda(settings):
    cliente = _cliente(settings)
    with cliente:
        assert cliente.get("/api/filtros").status_code == 200
        with db.conectar(settings.url_do_banco) as c:
            c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                      " WHERE datname = current_database() AND pid <> pg_backend_pid()")
        assert cliente.get("/api/filtros").status_code == 200


@pytest.fixture
def pool_pequeno(monkeypatch):
    """Pool de uma conexão só e espera curta: expõe quem segura conexão enquanto pede outra."""
    from psycopg_pool import ConnectionPool

    from rag_concursos.api import app as modulo

    class PoolPequeno(ConnectionPool):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **{**kwargs, "min_size": 1, "max_size": 1, "timeout": 2})

    monkeypatch.setattr(modulo, "ConnectionPool", PoolPequeno)


def test_perguntar_nao_segura_conexao_durante_busca_e_llm(settings, docs_dir, tmp_path, pool_pequeno):
    _ingerir_doc01(settings, docs_dir, tmp_path)
    r = _cliente(settings, FakeLLM(["Resposta [1]."])).post(
        "/api/perguntar", json={"pergunta": "O que é uma chave primária?"})
    assert r.status_code == 200, r.text
    assert r.json()["texto"] == "Resposta [1]."


def test_banco_fora_do_ar_devolve_503_sem_senha(pool_pequeno, caplog):
    s = Settings(database_url="postgresql://rag:SEGREDO123@127.0.0.1:1/rag?connect_timeout=1")
    cliente = TestClient(create_app(s, embedder_factory=lambda s: FakeEmbedder(),
                                    llm_factory=lambda s: FakeLLM([])), raise_server_exceptions=False)
    r = cliente.get("/api/filtros")
    assert r.status_code == 503
    assert "Banco de dados indisponível" in r.json()["detail"]
    assert "SEGREDO123" not in r.text and "SEGREDO123" not in caplog.text


def test_url_malformada_nao_sobe_a_api_nem_mostra_a_senha(caplog):
    s = Settings(database_url="postgresql://rag:ab%zzSEGREDO@127.0.0.1:1/rag")
    with pytest.raises(db.BancoIndisponivel) as erro:
        create_app(s, embedder_factory=lambda s: FakeEmbedder(), llm_factory=lambda s: FakeLLM([]))
    assert "SEGREDO" not in str(erro.value) and "SEGREDO" not in caplog.text
