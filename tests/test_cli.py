import os
import shutil

import pytest
from typer.testing import CliRunner

from rag_concursos.storage import db
from rag_concursos import cli
from banco_teste import novo_banco_url

runner = CliRunner()


@pytest.fixture
def ambiente(tmp_path, docs_dir, monkeypatch, fake_embedder):
    d = tmp_path / "docs"
    d.mkdir()
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    monkeypatch.setenv("DOCS_DIR", str(d))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DATABASE_URL", novo_banco_url())
    monkeypatch.chdir(tmp_path)  # evita ler o .env real
    monkeypatch.setattr(cli, "make_embedder", lambda settings: fake_embedder)
    return tmp_path


def test_cli_ingest_e_buscar(ambiente):
    r = runner.invoke(cli.app, ["ingest"])
    assert r.exit_code == 0, r.output
    assert "Processados: 1" in r.output
    r = runner.invoke(cli.app, ["buscar", "COUNT em LEFT JOIN", "--doc", "1"])
    assert r.exit_code == 0, r.output
    assert "DOC 01, p." in r.output


def test_cli_buscar_sem_indice(ambiente):
    r = runner.invoke(cli.app, ["buscar", "x"])
    assert r.exit_code == 2
    assert "rag ingest" in r.output


def test_cli_perguntar_sem_llm(ambiente, monkeypatch):
    from rag_concursos.llm.client import LLMUnavailable

    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0

    def sem_llm(settings):
        raise LLMUnavailable("Nenhum provedor de LLM configurado. Defina GEMINI_API_KEY...")

    monkeypatch.setattr(cli, "make_llm", sem_llm)
    r = runner.invoke(cli.app, ["perguntar", "x"])
    assert r.exit_code == 2
    assert "Nenhum provedor" in r.output


def test_cli_perguntar_mostra_fontes_e_aviso(ambiente, monkeypatch, fake_llm_cls):
    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["UNION ALL mantém duplicatas [1]."]))
    r = runner.invoke(cli.app, ["perguntar", "union all"])
    assert r.exit_code == 0, r.output
    assert "Fontes:" in r.output and "[1] DOC 01, p." in r.output
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["Sem fonte."]))
    r = runner.invoke(cli.app, ["perguntar", "outra pergunta"])
    assert "Atenção: a resposta não citou nenhum trecho" in r.output


def _prova_yaml(tmp_path):
    (tmp_path / "provas.yaml").write_text(
        "provas:\n"
        "  - id: sint-2025\n    orgao: Órgão\n    banca: Banca\n    ano: '2025'\n"
        "    arquivo_prova: prova.pdf\n    arquivo_gabarito: gab.pdf\n"
        "    gabarito_status: definitivo\n    bloco: GABARITO\n    questoes: 2\n"
        "    alternativas: 4\n    marcador: '^QUESTÃO (\\d+)\\b'\n    sequencial: true\n"
        "    alternativa: '^\\(([A-D])\\)\\s*(.*)$'\n",
        encoding="utf-8",
    )


def test_importar_provas_pasta_ausente_sai_2(ambiente):
    _prova_yaml(ambiente)
    r = runner.invoke(cli.app, ["importar-provas"])
    assert r.exit_code == 2
    assert "Pasta de provas não encontrada" in r.output


def test_importar_provas_imprime_resumo(ambiente, monkeypatch):
    from rag_concursos.provas import importador

    _prova_yaml(ambiente)
    (ambiente / "ProvasEGabaritos").mkdir()
    (ambiente / "ProvasEGabaritos" / "prova.pdf").write_bytes(b"")
    (ambiente / "ProvasEGabaritos" / "gab.pdf").write_bytes(b"")
    q = "Qual é a resposta correta para esta pergunta?\n(A) um\n(B) dois\n(C) três\n(D) quatro\n"
    prova = f"QUESTÃO 1\n{q}QUESTÃO 2\n{q}"
    monkeypatch.setattr(importador, "extract_pages",
                        lambda p: [prova] if p.name == "prova.pdf" else ["GABARITO\n1 A\n2 B\n"])
    r = runner.invoke(cli.app, ["importar-provas"])
    assert r.exit_code == 0, r.output
    assert "sint-2025: 2 questões (ok 2, preliminar 0, anulada 0, incompleta 0" in r.output
    r = runner.invoke(cli.app, ["importar-provas", "--prova", "nao-existe"])
    assert r.exit_code == 2 and "sint-2025" in r.output


def test_importar_provas_falha_numa_continua_e_sai_2(ambiente, monkeypatch):
    from rag_concursos.provas import importador

    _prova_yaml(ambiente)
    (ambiente / "ProvasEGabaritos").mkdir()  # sem os PDFs
    r = runner.invoke(cli.app, ["importar-provas"])
    assert r.exit_code == 2
    assert "sint-2025" in r.output


def test_importar_provas_pdf_corrompido_continua_e_sai_2(ambiente, monkeypatch):
    from pypdf.errors import PdfReadError

    from rag_concursos.provas import importador

    _prova_yaml(ambiente)
    yaml = (ambiente / "provas.yaml").read_text(encoding="utf-8")
    outra = yaml.split("provas:\n", 1)[1].replace("sint-2025", "sint-2024").replace("prova.pdf", "ruim.pdf")
    (ambiente / "provas.yaml").write_text(yaml + outra, encoding="utf-8")
    pasta = ambiente / "ProvasEGabaritos"
    pasta.mkdir()
    for nome in ("prova.pdf", "ruim.pdf", "gab.pdf"):
        (pasta / nome).write_bytes(b"")
    q = "Qual é a resposta correta para esta pergunta?\n(A) um\n(B) dois\n(C) três\n(D) quatro\n"

    def paginas(p):
        if p.name == "ruim.pdf":
            raise PdfReadError("EOF marker not found")
        return [f"QUESTÃO 1\n{q}QUESTÃO 2\n{q}"] if p.name == "prova.pdf" else ["GABARITO\n1 A\n2 B\n"]

    monkeypatch.setattr(importador, "extract_pages", paginas)
    r = runner.invoke(cli.app, ["importar-provas"])
    assert r.exit_code == 2, r.output
    assert "sint-2024: falhou: EOF marker not found" in r.output
    assert "sint-2025: 2 questões (ok 2" in r.output


def test_classificar_sem_documentos_sai_2_sem_llm(ambiente, monkeypatch, fake_llm_cls):
    from rag_concursos.material.models import Question
    from rag_concursos.storage import db

    conn = db.conectar(os.environ["DATABASE_URL"])
    db.replace_prova_questions(conn, "p", [
        Question("prv-p-01", "prova", None, None, None, None, "E?", {"A": "a"}, "A", None, "ok", [])])
    conn.close()
    llm = fake_llm_cls([])
    monkeypatch.setattr(cli, "make_llm", lambda s: llm)
    r = runner.invoke(cli.app, ["classificar"])
    assert r.exit_code == 2
    assert "Nenhum documento ingerido. Rode `rag ingest` primeiro." in r.output
    assert llm.chamadas == []


def test_avaliar_k_padrao_vem_do_settings(ambiente, monkeypatch, fake_llm_cls):
    _prepara_avaliacao(ambiente)
    monkeypatch.setenv("TOP_K", "3")
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["A"] * 80))
    saida = ambiente / "avaliacao.md"
    assert runner.invoke(cli.app, ["avaliar", "--saida", str(saida)]).exit_code == 0
    assert "Trechos recuperados por questão (k): 3" in saida.read_text(encoding="utf-8")
    assert runner.invoke(cli.app, ["avaliar", "--saida", str(saida), "--k", "2"]).exit_code == 0
    assert "Trechos recuperados por questão (k): 2" in saida.read_text(encoding="utf-8")


def test_classificar_interrompido_sai_2(ambiente, monkeypatch, fake_llm_cls):
    from rag_concursos.llm.client import LLMUnavailable
    from rag_concursos.material.models import Question
    from rag_concursos.storage import db

    conn = db.conectar(os.environ["DATABASE_URL"])
    conn.execute("INSERT INTO documentos VALUES (1, 'SQL', 'A', NULL, 'x.pdf', 'h')")
    db.replace_prova_questions(conn, "p", [
        Question("prv-p-01", "prova", None, None, None, None, "E?", {"A": "a"}, "A", None, "ok", [])])
    conn.close()
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(LLMUnavailable("cota")))
    r = runner.invoke(cli.app, ["classificar", "--limite", "5"])
    assert r.exit_code == 2
    assert "Classificadas: 0 (Geral: 0). Pendentes: 1." in r.output
    assert "Cota do LLM atingida" in r.output
    assert "Motivo: prv-p-01: cota" in r.output


def _prepara_avaliacao(ambiente):
    from rag_concursos.material.models import Question
    from rag_concursos.storage import db

    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0
    conn = db.conectar(os.environ["DATABASE_URL"])
    db.replace_prova_questions(conn, "p", [
        Question("prv-p-01", "prova", None, "FGV", None, None, "E sintético?", {"A": "a", "B": "b"}, "A",
                 None, "ok", [])])
    db.save_classificacao(conn, "prv-p-01", 1, "alta", "m")
    conn.close()


def test_avaliar_grava_relatorio(ambiente, monkeypatch, fake_llm_cls):
    _prepara_avaliacao(ambiente)
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["A", "B"] * 40))
    saida = ambiente / "rel" / "avaliacao.md"
    r = runner.invoke(cli.app, ["avaliar", "--saida", str(saida)])
    assert r.exit_code == 0, r.output
    texto = saida.read_text(encoding="utf-8")
    assert "Avaliação in-sample" in texto and "prv-p-01" not in texto.split("## Erros com RAG")[0]
    assert "Relatório gravado em" in r.output


def test_avaliar_interrompido_grava_parcial_e_sai_2(ambiente, monkeypatch, fake_llm_cls):
    from rag_concursos.llm.client import LLMUnavailable

    _prepara_avaliacao(ambiente)
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(LLMUnavailable("cota")))
    saida = ambiente / "avaliacao.md"
    r = runner.invoke(cli.app, ["avaliar", "--saida", str(saida), "--limite", "1"])
    assert r.exit_code == 2
    assert "Cota do LLM atingida" in r.output and "Motivo: prv-p-01: cota" in r.output
    assert "Avaliação parcial: 0 de 2 questões avaliadas" in saida.read_text(encoding="utf-8")


# ---------- estudo: simulado e desempenho ----------

def _semear(ambiente, questoes, classificar=None):
    """Grava questões sintéticas em rag.db (e, opcionalmente, `{id: doc_id}` como classificação)."""
    from rag_concursos.storage import db

    conn = db.conectar(os.environ["DATABASE_URL"])
    conn.execute("INSERT INTO documentos VALUES (1, 'SQL', 'A (se houver discursiva)', NULL, 'x.pdf', 'h') ON CONFLICT DO NOTHING")
    db.replace_prova_questions(conn, "p", questoes)
    for qid, doc in (classificar or {}).items():
        db.save_classificacao(conn, qid, doc, "alta", "m")
    conn.close()


def _respostas(ambiente):
    from rag_concursos.storage import desempenho_db as ddb

    conn = db.conectar(os.environ["DATABASE_URL"])
    try:
        return ddb.listar_respostas(conn)
    finally:
        conn.close()


def _quatro():
    return {letra: f"alt {letra}" for letra in "ABCD"}


def _q(n, **kw):
    from conftest import questao

    return questao(f"prv-p-{n:02d}", alternativas=_quatro(), **kw)


def test_simulado_registra_respostas_e_mostra_placar(ambiente):
    _semear(ambiente, [_q(1), _q(2)])
    r = runner.invoke(cli.app, ["simulado", "-n", "2"], input="A\nB\n")
    assert r.exit_code == 0, r.output
    assert "Acertos: 1 de 2" in r.output
    assert "Questão 1 de 2" in r.output and "A) alt A" in r.output
    assert "Correto!" in r.output and "Errado. Gabarito: A" in r.output
    assert len(_respostas(ambiente)) == 2


def test_simulado_letra_invalida_pergunta_de_novo(ambiente):
    _semear(ambiente, [_q(1)])
    r = runner.invoke(cli.app, ["simulado", "-n", "1"], input="X\nA\n")
    assert r.exit_code == 0, r.output
    assert "Alternativa inválida" in r.output
    assert len(_respostas(ambiente)) == 1
    assert "Acertos: 1 de 1" in r.output


def test_simulado_encerra_com_s_e_mantem_respostas(ambiente):
    _semear(ambiente, [_q(1), _q(2), _q(3)])
    r = runner.invoke(cli.app, ["simulado", "-n", "3"], input="A\ns\n")
    assert r.exit_code == 0, r.output
    assert "Acertos: 1 de 1" in r.output
    assert len(_respostas(ambiente)) == 1


def test_simulado_mostra_selo_preliminar_e_comentario(ambiente):
    _semear(ambiente, [_q(1, status="preliminar", comentario="Porque sim.")])
    r = runner.invoke(cli.app, ["simulado", "-n", "1"], input="A\n")
    assert r.exit_code == 0, r.output
    assert "gabarito preliminar" in r.output
    assert "Porque sim." in r.output
    assert "FGV/Órgão X/2025" in r.output


def test_simulado_sem_questoes_sai_2(ambiente):
    _semear(ambiente, [_q(1, status="anulada")])
    r = runner.invoke(cli.app, ["simulado", "-n", "1"])
    assert r.exit_code == 2
    assert "Nenhuma questão atende aos filtros" in r.output


def test_simulado_sem_banco_manda_ingerir(ambiente):
    r = runner.invoke(cli.app, ["simulado"])
    assert r.exit_code == 2
    assert "rag ingest" in r.output and "rag importar-provas" in r.output


def test_simulado_origem_invalida_sai_2(ambiente):
    _semear(ambiente, [_q(1)])
    r = runner.invoke(cli.app, ["simulado", "--origem", "xyz"])
    assert r.exit_code == 2
    assert "Origem desconhecida" in r.output


def test_simulado_revisao_usa_a_lista_de_revisao(ambiente):
    from rag_concursos.storage import desempenho_db as ddb

    _semear(ambiente, [_q(1), _q(2)])
    conn = db.conectar(os.environ["DATABASE_URL"])
    ddb.revisao_set(conn, "prv-p-02", 0, ddb.agora_iso())
    conn.close()
    r = runner.invoke(cli.app, ["simulado", "--revisao"], input="A\n")
    assert r.exit_code == 0, r.output
    assert "Questão 1 de 1" in r.output
    assert [x.questao_id for x in _respostas(ambiente)] == ["prv-p-02"]


def test_simulado_revisao_vazia_avisa(ambiente):
    _semear(ambiente, [_q(1)])
    r = runner.invoke(cli.app, ["simulado", "--revisao"])
    assert r.exit_code == 0, r.output
    assert "Sua lista de revisão está vazia." in r.output
    assert "Nenhuma questão atende aos filtros" not in r.output


def test_simulado_avisa_quando_ha_menos_questoes(ambiente):
    _semear(ambiente, [_q(1), _q(2)])
    r = runner.invoke(cli.app, ["simulado", "-n", "5"], input="A\nA\n")
    assert r.exit_code == 0, r.output
    aviso = "Só há 2 questões para esses filtros (pedidas: 5)."
    assert aviso in r.output
    assert r.output.index(aviso) < r.output.index("Questão 1 de 2")
    r = runner.invoke(cli.app, ["simulado", "-n", "2"], input="A\nA\n")
    assert "Só há" not in r.output


def test_desempenho_com_respostas_de_questoes_removidas_nao_quebra(ambiente):
    from rag_concursos.storage import desempenho_db as ddb

    _semear(ambiente, [_q(1)])
    conn = db.conectar(os.environ["DATABASE_URL"])
    ddb.inserir_resposta(conn, None, "prv-p-99", "A", True, ddb.agora_iso())
    conn.close()
    r = runner.invoke(cli.app, ["desempenho"])
    assert r.exit_code == 0, r.output
    assert "Nenhuma resposta registrada para as questões atuais do banco." in r.output


def test_desempenho_sem_banco_de_questoes_da_erro(ambiente):
    from rag_concursos.storage import desempenho_db as ddb

    (ambiente / "data").mkdir()
    conn = db.conectar(os.environ["DATABASE_URL"])
    ddb.inserir_resposta(conn, None, "prv-p-01", "A", True, ddb.agora_iso())
    conn.close()
    r = runner.invoke(cli.app, ["desempenho"])
    assert r.exit_code == 2
    assert "rag ingest" in r.output and "rag importar-provas" in r.output



def test_desempenho_sem_respostas(ambiente):
    r = runner.invoke(cli.app, ["desempenho"])
    assert r.exit_code == 0, r.output
    assert "Nenhuma resposta registrada ainda." in r.output


def test_desempenho_mostra_tema_banca_e_foco(ambiente):
    from rag_concursos.storage import desempenho_db as ddb

    qs = [_q(n) for n in range(1, 7)]
    _semear(ambiente, qs, classificar={q.id: 1 for q in qs})
    conn = db.conectar(os.environ["DATABASE_URL"])
    for i, q in enumerate(qs):
        ddb.inserir_resposta(conn, None, q.id, "A" if i < 2 else "B", i < 2, ddb.agora_iso())
    ddb.revisao_set(conn, qs[5].id, 0, ddb.agora_iso())
    conn.close()
    r = runner.invoke(cli.app, ["desempenho"])
    assert r.exit_code == 0, r.output
    assert "Respondidas: 6 · Acertos: 2 (33%)" in r.output
    assert "Por tema" in r.output and "SQL" in r.output
    assert "Por banca" in r.output and "FGV" in r.output
    assert "Foco sugerido:" in r.output and "DOC 01" in r.output
    assert "Ainda não praticados:\n  nenhum" in r.output
    assert "Em revisão: 1 questões" in r.output


def test_servir_chama_uvicorn_em_localhost(ambiente, monkeypatch):
    import sys
    import types

    import uvicorn

    app_falso = object()
    criacoes = []
    modulo = types.SimpleNamespace(create_app=lambda settings, **kw: criacoes.append(kw) or app_falso)
    monkeypatch.setitem(sys.modules, "rag_concursos.api.app", modulo)
    chamadas = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append((app, kw)))
    assert runner.invoke(cli.app, ["servir"]).exit_code == 0
    assert criacoes == [{"aquecer": True}]  # carrega o embedder ao subir, não na 1ª resposta
    assert chamadas == [(app_falso, {"host": "127.0.0.1", "port": 8000})]
    assert runner.invoke(cli.app, ["servir", "--host", "0.0.0.0", "--port", "9000"]).exit_code == 0
    assert chamadas[1] == (app_falso, {"host": "0.0.0.0", "port": 9000})


def _servir_falso(monkeypatch):
    import sys
    import types

    import uvicorn

    modulo = types.SimpleNamespace(create_app=lambda settings, **kw: object())
    monkeypatch.setitem(sys.modules, "rag_concursos.api.app", modulo)
    chamadas = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: chamadas.append(kw))
    return chamadas


def test_servir_mostra_url(ambiente, monkeypatch):
    web = ambiente / "web_dist"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    monkeypatch.setenv("WEB_DIR", str(web))
    chamadas = _servir_falso(monkeypatch)
    r = runner.invoke(cli.app, ["servir", "--port", "8123"])
    assert r.exit_code == 0, r.output
    assert "Interface web: http://127.0.0.1:8123/" in r.output
    assert "npm run build" not in r.output
    assert chamadas == [{"host": "127.0.0.1", "port": 8123}]


def test_servir_avisa_sem_build(ambiente, monkeypatch):
    monkeypatch.setenv("WEB_DIR", str(ambiente / "nao_existe"))
    chamadas = _servir_falso(monkeypatch)
    r = runner.invoke(cli.app, ["servir"])
    assert r.exit_code == 0, r.output
    assert "npm run build" in r.output
    assert "Interface web: http://" not in r.output
    assert chamadas == [{"host": "127.0.0.1", "port": 8000}]


def test_servir_com_url_malformada_sai_2_sem_senha(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://rag:ab%zzSEGREDO@127.0.0.1:1/rag")
    r = CliRunner().invoke(cli.app, ["servir"])
    assert r.exit_code == 2
    assert "DATABASE_URL inválida" in r.output and "SEGREDO" not in r.output
