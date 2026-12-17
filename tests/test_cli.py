import shutil

import pytest
from typer.testing import CliRunner

from rag_concursos import cli

runner = CliRunner()


@pytest.fixture
def ambiente(tmp_path, docs_dir, monkeypatch, fake_embedder):
    d = tmp_path / "docs"
    d.mkdir()
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    monkeypatch.setenv("DOCS_DIR", str(d))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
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

    conn = db.connect(ambiente / "data" / "rag.db")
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

    conn = db.connect(ambiente / "data" / "rag.db")
    conn.execute("INSERT INTO documentos VALUES (1, 'SQL', 'A', NULL, 'x.pdf', 'h')")
    conn.commit()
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
    conn = db.connect(ambiente / "data" / "rag.db")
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
